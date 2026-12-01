from dispatcher import Dispatcher
import logging
import json

logger = logging.getLogger(__name__)
logging.getLogger('urllib3').setLevel(logging.WARNING)

@Dispatcher.register("S3PL-30110EU")
def handle_S3PL(self):
    logger.debug("Handling: S3PL-30110EU")
    data = {}
    try:
        data['name'] = self.this['device']['Hostname']
        data['Type'] = self.this['device']['Type']
        data['IP'] = self.this['device']['IP']
        data['clearname'] = self.this['device']['clearname']
        data['Hardware'] = self.this['device']['Hardware']
        text = json.loads(self.this['response'].text)
        switch0_text = text['switch:0']
        data['uptime'] = text['sys']['uptime']
        data['source'] = switch0_text['source']        
        data['apower'] = switch0_text['apower']
        data['aenergy_total'] = switch0_text['aenergy']['total']
        data['aenergy_by_minute'] = switch0_text['aenergy']['by_minute']
        data['aenergy_minute_ts'] = switch0_text['aenergy']['minute_ts']
        data['voltage'] = switch0_text['voltage']
        data['current'] = switch0_text['current']
        data['freq'] = switch0_text['freq']
        data['output'] = switch0_text['output']
        data['temperature_tC'] = switch0_text['temperature']['tC']
    except Exception as e:
        logger.error(f"Error occurred while handling S3PL-30110EU: {e}")
        data = {}
    logger.debug(f"S3PL-30110EU data: {data}")
    return data

"""
{"ble":{"addr":"90:70:69:4e:9e:f6,p"},
"bthome":{},
"cloud":{"connected":true},
"infino:0":{"id":0},
"knx":{},
"matter":{"num_fabrics":0,"commissionable":false},
"mqtt":{"connected":false},
"plugs_ui":{},
"switch:0":
    {"id":0,
    "source":"init",
    "tag":null, 
    "output":true, 
    "apower":138.4, 
    "voltage":229.1, 
    "freq":50.0, 
    "current":0.752, 
    "aenergy":{"total":9489.170,"by_minute":[2269.149,2475.436,2269.149],"minute_ts":1795964520}, 
    "ret_aenergy":{"total":0.000,"by_minute":[0.000,0.000,0.000],"minute_ts":1795964520},
    "counts":{"on_time":1209390,"on_time_rst_ts":0,"switch_on":0,"switch_on_rst_ts":0,"on_above_thr":227399,"on_above_thr_rst_ts":0},
    "temperature":{"tC":40.8, "tF":105.4}
    },
"sys":{"mac":"9070694E9EF4",
    "restart_required":false,
    "time":"16:02",
    "unixtime":1795964524,
    "last_sync_ts":1795963155,
    "uptime":1097218,
    "ram_size":273724,
    "ram_free":101744,
    "ram_min_free":61816,
    "fs_size":917504,
    "fs_free":417792,
    "cfg_rev":19,
    "kvs_rev":0,
    "schedule_rev":7,
    "webhook_rev":0,
    "btrelay_rev":0,
    "bthc_rev":0,
    "available_updates":{},
    "reset_reason":3,
    "backup":{},
    "default_config":{"exists":false},
    "utc_offset":3600},
"wifi":{"sta_ip":"192.168.2.60",
        "status":"got ip",
        "ssid":"janzneu",
        "channel":11,
        "rssi":-64,
        "bssid":"08:b6:57:c5:84:96",
        "sta_ip6":["fe80::9270:69ff:fe4e:9ef4",
                    "2a02:3100:895c:9e00:9270:69ff:fe4e:9ef4",
                    "fd37:996c:b6d2:0:9270:69ff:fe4e:9ef4"]},
"ws":{"connected":false}}
"""