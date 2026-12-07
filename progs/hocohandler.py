
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
###############################################################
#       Gerät im Netz aber nicht in der yml-Datei -> Meldung an den User -> erl.
#   Gerät in der yml-Datei aber nicht im Netz -> Meldung an den User
#       Gerät im Netz und in der yml-Datei -> Daten auslesen und an Server -> erl.
#   Gerät im Netz und in der yml-Datei aber nicht erreichbar -> Meldung an den User

import logging 
import socket
import requests
import time
import yaml
import threading
import random
from zeroconf import ServiceBrowser, Zeroconf
from dispatcher import Dispatcher

logger = logging.getLogger(__name__)
logging.getLogger('urllib3').setLevel(logging.WARNING)

class DeviceHandler:
    allDevices = {}
    def __init__(self, cfg):
        self.cfg = cfg
        with open(f"{self.cfg['YMLPath']}/{self.cfg['Devices']}", 'r') as ymlfile:
            self.DevList = yaml.safe_load(ymlfile)
        logger.debug(self.DevList)
        
    def discover_devices(self, timeout=5):
        """Durchsucht das lokale Netzwerk nach Geräten."""
        zeroconf = Zeroconf()
        listener = DeviceListener(self.DevList)
        browser = ServiceBrowser(zeroconf, "_http._tcp.local.", listener)
        # Warte einige Sekunden, um Geräte zu finden
        time.sleep(timeout)
        zeroconf.close()
        return self.initDevices(listener)
    
    def initDevices(self, listener):
        knownDevices = 0
        unknownDevices = 0
        
        if listener.devices:
            for full_name in listener.devices:
                logger.debug(f"Processing device: {full_name}")
                if full_name in self.allDevices:
                    logger.debug(f"Device {full_name} already processed. Skipping.")
                    continue
                self.allDevices[full_name] = {}
                this = self.allDevices[full_name]
                this['FullName'] = full_name
                this['Hostname'] = listener.devices[full_name]['info'].server.split('.')[0]  # Hostname extrahieren
                this['isknown'] = True
                try:
                    device = self.DevList[this['Hostname']]
                except KeyError:
                    logger.warning(f"Device {this['Hostname']} not found in {self.cfg['Devices']}. Please add it to the yml file.")
                    unknownDevices += 1
                    this['isknown'] = False
                    this['isonline'] = False
                    break
                this['IP'] = listener.devices[full_name]['IP']
                this['Type'] = device['Type']
                this['Template'] = self.DevList[device['Type']]
                this['clearname'] = device['name']
                this['Protocol'] = this['Template']['Protocol']
                this['Cycle'] = device['Cycle']
                this['Hardware'] = this['Template']['Hardware']
                this['InfoURL'] = this['Template']['InfoURL']
                this['ServerPort'] = device['ServerPort']
                this['ServerName'] = device['ServerName']
                this['Retry'] = device['Retry']
                this['isonline'] = True
                this['service'] = Service(self.cfg, this)
                logger.debug(f"device: '{this['Hostname']}' is defined in devs.yml.")
                logger.debug(f"Protocol is {this['Protocol']}")
                if this['isknown']:
                    knownDevices += 1
                else:
                    unknownDevices += 1
        else:
            logger.debug("No devices found in the network.")
                    
        logger.debug(f"got {knownDevices} new devices of {len(listener.devices)} detected devices. Please check the {unknownDevices} unrecognised devices in {self.cfg['YMLPath']}/devs.yml")
        return self.allDevices

class DeviceListener:
    """Listener für Shelly-Geräte, um IP-Adressen zu sammeln."""
    def __init__(self, DevList):
        self.DevList = DevList
        self.devices = {}

    def remove_service(self, zeroconf, type, name):
        # Entfernen von Diensten (nicht benötigt)
        pass

    def add_service(self, zeroconf, type, name):
        # Hinzufügen von Diensten
        info = zeroconf.get_service_info(type, name)
        ip_address = socket.inet_ntoa(info.addresses[0])
        self.devices[name] = ip_address
        self.devices[name] = {}
        self.devices[name]['IP'] = ip_address
        self.devices[name]['info'] = info
        self.devices[name]['zeroconf'] = zeroconf
        logger.debug(f"found device: {name} with IP {ip_address}")

    def update_service(self, zeroconf, service_type, name):
        logger.debug("### mDNS service updated: ### %s", name)
        pass
           
class Service:
    def __init__(self, cfg, this):
        self.this = this
        self.name = self.this['Hostname']
        self.cfg = cfg
        #threading.Thread(target=self._monitoring_thread, daemon=True).start()
        self.cfg['ThreadManager'].start(f"monitoring for {self.name}", target=self.__monitoring_thread__, args=())
        pass
    
    def __monitoring_thread__(self, stop_event: threading.Event):
        delay = random.randint(1, 60)  # prevent that all devices are asking at the same time
        logger.info(f"starting monitoring thread for {self.name} with initial delay of {delay} s")
        time.sleep(delay)                
        while not stop_event.is_set():            
            logger.debug(f"calling {self.name} with protocol: {self.this['Protocol']}")
            if self.this['Protocol'] != 'unknown':
                try:
                    logger.debug(f"Monitor active: {self.name}")
                    devrsp = self.read()
                    self.this['last_response'] = time.time()
                except Exception as e:
                    logger.error(f"error response from: {self.name}: {e}")
                    pass
                try:
                    self.sendServer(devrsp)
                except Exception as e:
                    logger.error(f"error sending to server: {self.name}: {e}")
                    pass
            else:
                logger.error(f"unknown protocol for device {self.name}")
                stop_event.wait(120)
            if stop_event.wait(self.this['Cycle']):
                break            
        
    def sendServer(self, infos):
        #logger.info((infos))
        if self.this['Protocol'] == 'unknown':
            logger.error("unknown Protocol")
            return None
        if self.this['Protocol'] == 'Gen 1':
            logger.debug("Gen 1 protocol")
        elif self.this['Protocol'] == 'Gen 2':
            logger.debug("Gen 2 protocol")
        elif self.this['Protocol'] == 'Gen 3':
            logger.debug("Gen 3 protocol")
        elif self.this['Protocol'] == 'ESP':
            logger.debug("ESP protocol")
        else:
            logger.error("wrong Protocol")
            return None

        #logger.debug(f"Sending: {infos}")
        attempt = 0
        max_retries = self.this.get('retry', 1)
        while attempt < max_retries:
            try:
                #infos.pop('name', None)  # entfernen, da nicht relevant
                logger.debug(f"try to reach server: {attempt}")
                logger.debug(f"data: {infos}")
                response = requests.post(f"http://{self.this['ServerName']}.local:{self.this['ServerPort']}", json=infos)
                logger.debug(f"getting: {response}")
                break
            except Exception as e:
                attempt += 1
                if attempt == max_retries:
                    logger.error(f"could not send to server http://{self.this['ServerName']}.local:{self.this['ServerPort']} (after {max_retries} retries)")
        logger.debug(f"Answer: {response.text}, {self.this['Hostname']}")                
        pass    

    def read(self):
        logger.debug(f"reading from device: {self.name} --- URL: {self.this['InfoURL']}")
        max_retries = self.this.get('Retry', 1)  # Standardmäßig 1 Versuch, falls 'retry' nicht gesetzt ist
        result = {}
        
        #Dispatcher.handle()
        #data = {"Type": f"{self.this['Type']}"+"2"}
        #d = Dispatcher(data)
        
        if self.this['IP'] is None:
            logger.error(f"{self.name}: no IP address found")
            return result   
        logger.debug(f"starting reading from device {self.name} with max_retries={max_retries}")     
        for retry in range(max_retries):
            try:
                res = requests.get(f"http://{self.this['IP']}/{self.this['InfoURL']}", timeout=5)
                logger.debug(f"{self.name}: {res}")
                if res.ok:
                    dispatch_data = {
                        "Type": self.this['Type'],
                        "device": self.this,
                        "response": res,
                    }
                    data = Dispatcher(dispatch_data).handle()
                    result = data
                    break  # Erfolgreiche Anfrage, Schleife verlassen
                else:
                    raise ValueError(f"endpoint was we have no endpoint anymore")
            except Exception as e:
                if self.this['isonline']:
                    logger.debug(f"{self.name}: Retry {retry} failed.")
                    result = f"{self.name}: cant get data from device with {self.this['IP']} ({e})"
                if retry >= (max_retries-1):
                    logger.warning(f"{self.name}: All retries failed: {result}")
                    self.this['isonline'] = False
                time.sleep(2)  # kurze Pause vor dem nächsten Versuch
        logger.debug(f"{self.name}: needed {retry + 1} of {max_retries} retries.")
        logger.debug(f"---> {self.name}: reading done: {result}")
        return result
            
            