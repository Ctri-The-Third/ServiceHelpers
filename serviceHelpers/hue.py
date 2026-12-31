import logging
import json

import requests
import time
import threading

from datetime import datetime, timedelta

from serviceHelpers.models.hueBulb import hueBulb, bulbState
from serviceHelpers._common import _request_and_validate, _get_and_validate, _put_and_validate
class huehelper():
    
    def __init__(self,bridge_ip,bridge_user,deviceIdentifier = None) -> None:
        
        
        self.bridge_ip = bridge_ip
        self.bridge_user = bridge_user
        self.devices_by_name = {}
        self.devices_by_id = {}
        self.authenticate()
        self.get_devices()
        self.logger = logging.getLogger("HueHelper")
        self.target_devices = []
        pass 

    

    def authenticate(self) -> None:
        self.is_ready = False
        if self.bridge_ip is None:
            self._getIP()
        if self.bridge_user is None:
            self._link_button_loop()
        self.is_ready = True
        return 


    def get_devices(self) -> None:
        if not self.is_ready:
            return {}
        
        url = f"http://{self.bridge_ip}/api/{self.bridge_user}/lights"
        r =  hue_request_and_validate(method="get", url=url)

        lights = r.content
        self.devices_by_name = {} 
        for light_key, light in lights.items():
            light["deviceIDonBridge"] = light_key
            
            new_bulb = hueBulb(self,api_obj=light)
            self.devices_by_name[new_bulb.name] = new_bulb
            self.devices_by_id[light_key] = new_bulb
        return self.devices_by_name

    def get_device(self,bulbID:int) -> None:
        "use the device ID (numerical), not name"
        url = f"http://{self.bridge_ip}/api/{self.bridge_user}/lights/{bulbID}"
        r = hue_request_and_validate(method="get", url=url)
        if r:
            r = r.content

        r["deviceIDonBridge"] = bulbID
        new_bulb = hueBulb(self,api_obj=r)

        self.devices_by_name[new_bulb.name] = new_bulb
        return new_bulb

    def set_light_state(self, light_id:int, hue:int = None, saturation:int = None, brightness:int = None, switched_on:bool = None, force=False):
        """hue - the new colour to set (leave blank to unchange), 0-65535.
           saturation - how vibrant / washed out it is. 0-255 
           brightness - how bright the light is 0-255"""
        new_state = bulbState(switched_on, brightness, hue, saturation)
        target = self.devices_by_id[f"{light_id}"]
        target:hueBulb
        target.set_new_state(new_state, force)

        

    def get_light_state(self, light_id:int) -> bulbState:
        """"""
        self.get_device(light_id)
        pass 




    def pulse_lights(self,hue,sat,bri = None, rate = 0.5, duration = 0.1 ):
        #pulse only the config named lights a fixed colour at a fixed rate for a specific duration in seconds
        cachedSettings = {}
        pulseStates = {}
        redstate = bulbState.generateONbulbstate()
        redstate.hue = hue
        redstate.saturation = sat
        endtime = datetime.now() + timedelta(seconds=duration)
        if bri != None:
            redstate.brightness = bri 
    
        for deviceName in self.target_devices:
            device:hueBulb = self.devices_by_name.get(deviceName)
            if device is None:
                pass 
            else:
                cachedSettings[device.name] = self.get_device(device.id).state #47104-blue #25600-green
                pulseStates[device.name]= []
                pulseStates[device.name].append(redstate)
                pulseStates[device.name].append(cachedSettings[device.name])
                t = threading.Thread(target=huehelper._pulseLight,args=(self, device,endtime,rate,pulseStates[device.name],True))
                t.start()
        


        time.sleep(duration+rate+rate)
        print("Resetting devices...")
        for deviceName in self.target_devices:
            device = self.devices_by_name.get(deviceName)
            cachedState = cachedSettings.get(deviceName)
            if device is None or cachedState is None:
                pass 
            else:
                print("%s\t%s"%(device.name,cachedState))

                device.setNewState(cachedState)

    def _pulseLight(self,device,endtime,rate,pulseStates,force = True):
        
        counter = 0 
        while datetime.now() < endtime: #we can make it blink for an extended time, not an on-and-off flash.
            print("%s-%s\t%s"%(counter,device.name,pulseStates[counter%len(pulseStates)]))
            success = device.setNewState(pulseStates[counter%len(pulseStates)],force)
            if not success:
                print("Something messed with the bulb since we last touched it. Aborting")
                break
                    
            counter += 1 
            time.sleep(rate)
    

    def _getIP(self) -> None:
        if self.bridge_ip is None or self.bridge_ip == "":
            result = json.loads(requests.get("https://discovery.meethue.com/").content)
            if len(result) == 0:
                logging.warning("Couldn't discover Hue IP address")                
            if len(result) > 1:
                logging.warning("More than one Bridge present, selecting first")
            try:
                self.bridge_ip = result[0]["internalipaddress"]
            except:
                logging.error("Couldn't parse bridge IP result from discovery")
            

    def _link_button_loop(self) -> str:
        print("Press link button")
        logging.info("Need to press the link button to continue")
        url = "http://{host}/api".format(host=self.bridge_ip)
        body = json.dumps({"devicetype":"tmp-lightbulbs#noUniqueID"})
        isValid = False 
        status_code = 200 
        while not isValid or status_code != 200 :
            responseObj = requests.post(url=url,data=body)
            status_code = responseObj.status_code
            responses = json.loads(responseObj.content)
            for response in responses:
                if "success" not in response:
                    
                    time.sleep(.2)
                else:
                    success = response["success"]
                    if "username" in success:
                        self.bridge_user = success["username"]
                        logging.info("Successfully got a username from the Hue Bridge")
                        isValid = True 
        

def hue_request_and_validate(**kwargs):
    if "method" not in kwargs:
        raise KeyError("method not specified")
    method = kwargs["method"]
    if isinstance(method,str):
        if method == "get":
            method = requests.get
            
        elif method == "put":
            method = requests.put
        else:
            raise ValueError("method %s not found", method)
    kwargs["method"] = method
    r = _request_and_validate(**kwargs)
    if not r:
        return r
    if "error" in r.content:
        r.okay = False
        r.error = r.content["error"]
    if isinstance(r.content, list):
        for c in r.content:
            if "error" in c:
                r.okay = False
                r.error = "" if isinstance(r.error, int) else r.error
                r.error += c["error"]["description"]
    
    return r