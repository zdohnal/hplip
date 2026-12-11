# -*- coding: utf-8 -*-
#
# (c) Copyright 2003-2015 HP Development Company, L.P.
#
# This program is free software; you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation; either version 2 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program; if not, write to the Free Software
# Foundation, Inc., 59 Temple Place, Suite 330, Boston, MA  02111-1307 USA
#
# Author: Nitin Kumar
#

# StdLib
import time
import io
import binascii
import xml.parsers.expat
from string import *
import json, ast
import random #for generating random session ID
import string #for generating random session ID

# Local
from .g import *
from . import device, utils
from .sixext import to_bytes_utf8
from base.sixext import PY3, to_bytes_utf8, to_unicode, to_string_latin, to_string_utf8, xStringIO
from .sixext.moves import http_client
import json, ast
import sys
import base64
import time

MAX_RETRIES = 5
token = ''
auth_scheme = ''
adaptorId = ''
hostname=''

CDM_AUTH_REQ_OAUTH2 = "/cdm/oauth2/v1/token"
CDM_AUTH_REQ_REMOTE = "/cdm/remoteAuthentication/v1/tokens"
CDM_AUTH_REQ_REMOTE_CONFIG = "/cdm/remoteAuthentication/v1/config"
CDM_AUTH_REQ_REMOTE_CAPS = "/cdm/remoteAuthentication/v1/capabilities"
CDM_AUTH_REQ_PUSHBUTTONS = "/cdm/remoteAuthentication/v1/pushbuttons"
CDM_ADP_CONF = "/cdm/ioConfig/v2/adapterConfigs"
CDM_WIFI_SCAN = "/cdm/ioConfig/v2/wifiScan"
#CDM_WLAN_PROFILE = "/cdm/ioConfig/v2/wlanProfiles" #Old and deprecated replaced by wirelessConfig service
CDM_WIRELESS_CONFIG = "/cdm/ioConfig/v2/wirelessConfig"
CDM_WIFI_DIAG = "/ioConfig/v2/wifiDiagnostics"
CDM_SERVICE_DISCOVERY = "/cdm/servicesDiscovery" #this can be used to query device CDM services tree

HTTP_OK = 200
HTTP_CREATED = 201
HTTP_ACCEPTED = 202
HTTP_NOCONTENT = 204
HTTP_ERROR = 500
HTTP_UNAUTHORIZED = 401
HTTP_BAD_REQUEST = 400
HTTP_INVALID_GRANT = 409

AUTH_SCHEME_BEARER = "Bearer"
AUTH_SCHEME_BASIC = "Basic"
# remoteAuthentication tokens act as the admin password and are sent via HTTP Basic auth with this fixed username
REMOTE_AUTH_BASIC_USER = "admin"

def _set_token(value, scheme):
    global token, auth_scheme
    token = value
    auth_scheme = scheme

def _clear_token():
    _set_token('', '')

def _auth_header():
    if not token:
        return ''
    if auth_scheme == AUTH_SCHEME_BASIC:
        creds = base64.b64encode(("%s:%s" % (REMOTE_AUTH_BASIC_USER, token)).encode('utf-8')).decode('ascii')
        return "Authorization: Basic %s\r\n" % creds
    return "Authorization: Bearer %s\r\n" % token

def getOAuth2Supported(dev):
    """Returns True/False per remoteAuthentication capabilities 'oauth2Supported', or None if unknown."""
    try:
        data, respcode = http_get_req(dev, CDM_AUTH_REQ_REMOTE_CAPS)
    except Exception as e:
        log.debug("CDM_AUTH_REQ_REMOTE_CAPS request failed: %s" % e)
        return None
    if respcode != HTTP_OK:
        log.debug("CDM_AUTH_REQ_REMOTE_CAPS Failed With Response Code %s" % respcode)
        return None
    try:
        caps = json.loads(data.strip())
    except Exception as e:
        log.debug("Unable to parse CDM_AUTH_REQ_REMOTE_CAPS response: %s" % e)
        return None
    log.debug("CDM CDM_AUTH_REQ_REMOTE_CAPS: %s" % caps)
    value = caps.get('oauth2Supported')
    # Some firmware reports this as a JSON boolean instead of the "true"/"false" string enum
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.strip().lower() == 'true'
    return None

def flushThePort(dev):
    response = io.BytesIO()
    timeout = 1
    dev.openEWS_LEDM()
    try:
        dev.readLEDMAllData(dev.readEWS_LEDM, response, timeout)
    except Error:            
        log.debug("Unable to read LEDM Channel")
    finally:
        dev.closeLEDM()
def getCDMToken_pushbutton(dev):
    flushThePort(dev)
    _clear_token()
    #check if pushbutton is enabled
    data = {}
    data, respcode = http_get_req(dev, CDM_AUTH_REQ_REMOTE_CONFIG)
    if respcode not in [HTTP_ACCEPTED,HTTP_NOCONTENT,HTTP_OK]:
        log.debug("CDM  CDM_AUTH_REQ_REMOTE_CONFIG Failed With Response Code %d" % respcode)
    data = json.loads(data.strip())
    data = ast.literal_eval(json.dumps(data))
    log.debug("CDM CDM_AUTH_REQ_PUSHBUTTONS:  %s" %data)
    if data["pushbuttonEnabled"] == "true":
        log.debug("Pushbutton is Enabled")
        
        #generate unique session ID in the format 12345678-1234-1234-1234-1234567890ab
        part1 = ''.join(random.choices(string.digits, k=8))
        part2 = ''.join(random.choices(string.digits, k=4))
        part3 = ''.join(random.choices(string.digits, k=4))
        part4 = ''.join(random.choices(string.digits, k=4))
        part5 = ''.join(random.choices(string.digits, k=10))
        last_two_letters = ''.join(random.choices(string.ascii_lowercase, k=2))
        random_session_id = f"{part1}-{part2}-{part3}-{part4}-{part5}{last_two_letters}"
        log.debug("Generated random session ID: %s" % random_session_id)

        # Prepare and send the pushbutton request
        data = {}
        data["version"] =  "1.0.0"
        data["pushbuttonTimeout"] = "30"
        data["pushbuttonSessionId"] = random_session_id
        data = json.dumps(data)
        data, respcode = http_post_req(dev, CDM_AUTH_REQ_PUSHBUTTONS, data)
        if respcode not in [HTTP_ACCEPTED,HTTP_NOCONTENT,HTTP_OK,HTTP_CREATED]:
            log.debug("CDM CDM_AUTH_REQ_PUSHBUTTONS Failed With Response Code %d" % respcode)
        else:
            data = json.loads(data.strip())
            data = ast.literal_eval(json.dumps(data))
            log.debug("CDM CDM_AUTH_REQ_PUSHBUTTONS %s" %data)
            pushbuttonSessionId = data["pushbuttonSessionId"]
            data = {}
            data["version"]="1.0.0"
            data['grantType'] = "pushbuttonSessionId"
            data['code'] = pushbuttonSessionId
            data = json.dumps(data)
            data, respcode = http_post_req(dev, CDM_AUTH_REQ_REMOTE, data)
            if respcode not in (HTTP_OK, HTTP_CREATED):
                log.debug("CDM_AUTH_REQ_REMOTE Request Failed With Response Code %d" % respcode)
                return False
            else:
                data = json.loads(data.strip())
                data = ast.literal_eval(json.dumps(data))
                _set_token(data['token'], AUTH_SCHEME_BASIC)
                return True
    else:
        log.debug("Pushbutton is disabled. trying with pin authentication")
        return False
        

def _getRemoteAuthPinToken(dev, password):
    data, respcode = http_get_req(dev, CDM_AUTH_REQ_REMOTE_CONFIG)
    if respcode not in [HTTP_ACCEPTED,HTTP_NOCONTENT,HTTP_OK]:
        log.debug("CDM  CDM_AUTH_REQ_REMOTE_CONFIG Failed With Response Code %d" % respcode)
        return False
    data = json.loads(data.strip())
    data = ast.literal_eval(json.dumps(data))
    log.debug("CDM CDM_AUTH_REQ_REMOTE_CONFIG:  %s" %data)
    if data.get("pinLabelEnabled") != 'true':
        log.error("Pushbutton and Pin Label are disabled. Please enable Pushbutton or PIN authentication ")
        return False
    log.debug("Pin Label is Enabled")
    data = {}
    data["version"]="1.0.0"
    data['grantType'] = "pin"
    data['code'] = password
    data = json.dumps(data)
    data, respcode = http_post_req(dev, CDM_AUTH_REQ_REMOTE, data)
    if respcode not in (HTTP_OK,HTTP_CREATED):
        log.debug("CDM_AUTH_REQ_REMOTE Request Failed With Response Code %d" % respcode)
        if respcode == HTTP_INVALID_GRANT:
            log.error ("Invalid printer pin please try again with correct printer pin ")
        return False
    data = json.loads(data.strip())
    data = ast.literal_eval(json.dumps(data))
    _set_token(data['token'], AUTH_SCHEME_BASIC)
    log.debug("Authenticated via CDM_AUTH_REQ_REMOTE, using Basic authorization")
    return True

def getCDMToken(dev, uname, password):
    flushThePort(dev)
    _clear_token()

    oauth2Supported = getOAuth2Supported(dev)
    if oauth2Supported is False:
        log.debug("oauth2Supported is false, using CDM_AUTH_REQ_REMOTE")
        return _getRemoteAuthPinToken(dev, password)

    # oauth2Supported is true or unknown: try CDM_AUTH_REQ_OAUTH2 first
    data = {}
    data['grant_type'] = "password"
    data['username'] = uname
    data['password'] = password
    data = json.dumps(data)
    auth = 'token'
    data, respcode = http_post_req(dev, CDM_AUTH_REQ_OAUTH2, data, auth)
    if respcode == HTTP_OK:
        data = json.loads(data.strip())
        data = ast.literal_eval(json.dumps(data))
        token_type = str(data.get('token_type', AUTH_SCHEME_BEARER)).strip().lower()
        scheme = AUTH_SCHEME_BASIC if token_type == 'basic' else AUTH_SCHEME_BEARER
        _set_token(data['access_token'], scheme)
        log.debug("Authenticated via CDM_AUTH_REQ_OAUTH2, using %s authorization" % scheme)
        return True

    log.debug("CDM_AUTH_REQ_OAUTH2 Request Failed With Response Code %d" % respcode)
    if respcode == HTTP_BAD_REQUEST:
        log.error ("Invalid printer pin please try again with correct printer pin ")
        return False
    log.debug("retrying with CDM_AUTH_REQ_REMOTE %d" % respcode)
    return _getRemoteAuthPinToken(dev, password)

def _read_slow_response(dev, readtimeout, max_reads):
    """Read an HTTP response that the device may only send after a long operation (e.g. a WiFi scan).
    Each attempt re-reads the channel; returns (data, respcode), or ("", HTTP_ERROR) if nothing arrives."""
    reply = xStringIO()
    for attempt in range(1, max_reads + 1):
        dev.readLEDMData(dev.readEWS_LEDM, reply, readtimeout)
        if reply.getvalue():
            break
        log.debug("No response yet after %d s, waiting ... (attempt %d/%d)" % (readtimeout * attempt, attempt, max_reads))
    if not reply.getvalue():
        log.debug("No response received within %d s" % (readtimeout * max_reads))
        return "", HTTP_ERROR
    reply.seek(0)
    response = http_client.HTTPResponse(reply)
    try:
        response.begin()
    except Exception as e:
        log.debug("Unable to parse response: %s, raw: %r" % (e, reply.getvalue()[:200]))
        return "", HTTP_ERROR
    return response.read(), response.getcode()

def http_put_req(dev, URI, data):
    data_json = json.dumps(data)

    dev.openEWS_LEDM()
    dev.writeEWS_LEDM("""PUT %s HTTP/1.1\r\nContent-Type: application/json\r\nUser-Agent: hplip\r\nAccept: */*\r\nHost:localhost\r\nConnection: keep-alive\r\nContent-Length: %s\r\n%s\r\n"""%(URI,len(data_json), _auth_header()))
    dev.writeEWS_LEDM(data_json)
    try:
        return _read_slow_response(dev, 6, 10)
    except Error:
        dev.closeEWS_LEDM()
        log.debug("Unable to read EWS_LEDM Channel")
        return "", HTTP_ERROR
        
        
#Post Request
def http_post_req(dev, URI, data_json ,auth = None):
    dev.openEWS_LEDM()
    dev.writeEWS_LEDM("""POST %s HTTP/1.1\r\nContent-Type: application/json\r\nUser-Agent: hplip\r\nAccept: */*\r\nCache-Control: no-cache\r\nHost:localhost\r\nConnection: keep-alive\r\nContent-Length: %s\r\n%s\r\n"""%(URI,len(data_json), _auth_header()))

    dev.writeEWS_LEDM(data_json)
    reply = xStringIO()
    try:
        dev.readLEDMData(dev.readEWS_LEDM,reply)
        reply.seek(0)
        response = http_client.HTTPResponse(reply)
        response.begin()
        respcode = response.getcode()
        data = response.read()
        return data, respcode
    except :
        dev.closeEWS_LEDM()
        log.debug("Unable to read EWS_LEDM Channel")
        return "",HTTP_ERROR

#Patch Request
def http_patch_req(dev, URI, data):
    readtimeout = 15
    # Some devices (e.g. Smart Tank 490) hold the PATCH wifiScan reply until the scan finishes
    max_reads = 8
    data_json = json.dumps(data)

    dev.openEWS_LEDM()
    dev.writeEWS_LEDM("""PATCH %s HTTP/1.1\r\nContent-Type: application/json\r\nUser-Agent: hplip\r\nAccept: */*\r\nHost:localhost\r\nConnection: keep-alive\r\nContent-Length: %s\r\n%s\r\n"""%(URI,len(data_json), _auth_header()))
    dev.writeEWS_LEDM(data_json)
    try:
        return _read_slow_response(dev, readtimeout, max_reads)
    except Error:
        dev.closeEWS_LEDM()
        log.debug("Unable to read EWS_LEDM Channel")
        return "", HTTP_ERROR

#Get Request
def http_get_req(dev, URI):
    dev.openEWS_LEDM()
    dev.writeEWS_LEDM("""GET %s HTTP/1.1\r\nContent-Type: application/json\r\nUser-Agent: hplip\r\nAccept: */*\r\nCache-Control: no-cache\r\nHost:localhost\r\nConnection: keep-alive\r\nContent-Length: %s\r\n%s\r\n"""%(URI,len(URI), _auth_header()))

    reply = xStringIO()
    try:
        dev.readLEDMData(dev.readEWS_LEDM,reply, 30)
        reply.seek(0)
        response = http_client.HTTPResponse(reply)
        response.begin()
        respcode = response.getcode()
        data = response.read()
        return data, respcode
    except Error:
        dev.closeEWS_LEDM()
        log.debug("Unable to read EWS_LEDM Channel")

def eth_connect_check(dev):
    global adaptorId
    rdata, respcode = http_get_req(dev, adaptorId)
    if not(respcode == HTTP_OK):
        log.debug("Request Failed With Response Code %d" % respcode)
        return False
    try:
        data = json.loads(rdata.strip())
    except json.JSONDecodeError:
        log.debug("JSON Decode Error, response was: %s" % rdata)
    except Exception as e:
        log.debug("Unexpected error while decoding JSON: %s" % str(e))
        return False
    #data = ast.literal_eval(json.dumps(data))

    rdata=""
    max_tries = 0
    while max_tries < MAX_RETRIES and data.get('connectionState') != 'connected':
        max_tries += 1
        time.sleep(5)
        rdata, respcode = http_get_req(dev, adaptorId)
        if respcode != HTTP_OK or not rdata:
            log.debug("Request Failed With Response Code %s" % respcode)
            return False
        try:
            data = json.loads(rdata.strip())
        except Exception:
            log.debug("Invalid/empty JSON in eth_connect_check retry response")
            return False

    return data.get('connectionState') == 'connected'

def getHostname(dev):
    global hostname
 
    return hostname

def getWifiAdaptorID(dev):
    global adaptorId
    rVal = []
    data, respcode = http_get_req(dev, CDM_ADP_CONF)
    if not(respcode == HTTP_OK):
        log.debug("Request Failed With Response Code %d" % respcode)
        return rVal
    data = json.loads(data.strip())
    data = ast.literal_eval(json.dumps(data))
    for each in data:
        if each == 'wifi0' or each == 'wifi1':
            rVal.append(data[each]['links'][0]['href'])
            rVal.append(data[each]['adapterName'])
    if(rVal):
        adaptorId = rVal[0]
    return rVal

def setAdaptorPower(dev, adaptor_list):
    state = ''
    presense = ''
    adaptor_id=-1
    adaptorName =""
    adaptor_id = adaptor_list[0]
    adaptorName = adaptor_list[1]
    d = {'enabled' : 'true'}
    data,respcode = http_patch_req(dev, adaptor_id, d)
    if respcode not in [HTTP_ACCEPTED,HTTP_NOCONTENT,HTTP_OK]:
        log.debug("Request Failed With Response Code %s" % respcode)
        return -1, adaptorName, state, presense
    return adaptor_id, adaptorName, state, presense

def performScan(dev, adaptor_id):
    ret ={}
    '''
    #use this block to enable CDM service discovery
    data, respcode = http_get_req(dev, CDM_SERVICE_DISCOVERY)
    if respcode not in [HTTP_ACCEPTED,HTTP_NOCONTENT,HTTP_OK]:
        log.debug("CDM service discovery Failed With Response Code %d" % respcode)
    else:
        data = json.loads(data.strip())
        data = ast.literal_eval(json.dumps(data))
        log.debug("CDM service discovery tree: /n%s" %data)
    '''

    data, respcode = http_get_req(dev, CDM_WIFI_SCAN)
    if respcode not in [HTTP_ACCEPTED,HTTP_NOCONTENT,HTTP_OK]:
        log.debug("get cdm wifiscan Request Failed With Response Code %d" % respcode)
        return

    data = {'state' : 'scanProcessing', 'scanType'  : 'undirected'}
    rdata,respcode = http_patch_req(dev, CDM_WIFI_SCAN, data)
    if respcode not in [HTTP_ACCEPTED,HTTP_NOCONTENT,HTTP_OK]:
        log.debug("patch cdm wifiscan Request Failed With Response Code %d" % respcode)
        return

    scan_state = "scanProcessing"
    while(scan_state != "readyToScan"):
        data, respcode = http_get_req(dev, CDM_WIFI_SCAN)
        if respcode not in [HTTP_ACCEPTED,HTTP_NOCONTENT,HTTP_OK]:
            log.debug("get cdm wifiscan Request Failed With Response Code %d" % respcode)
            return
        else:
            data = json.loads(data.strip())
            data = ast.literal_eval(json.dumps(data))
            scan_state = data["state"]



    URI = "%s/%s" % (CDM_WIFI_SCAN, "wifiNetworks")
    data, respcode = http_get_req(dev, URI)
    if not(respcode == HTTP_OK):
        log.debug("get cdm wifiNetworks list Request Failed With Response Code %d" % respcode)
        return
    data = json.loads(data.strip())
    data = ast.literal_eval(json.dumps(data))
    elementCount = len(data['wifiNetworkList'])
    ret['numberofscanentries'] = elementCount
    ret['signalstrengthmin'] = 5
    ret['signalstrengthmax'] = 0
    if elementCount == 1:
        pass
    else:
        for a in range(elementCount):
            ret['ssid-%d' % a] = data['wifiNetworkList'][a]['ssid']
            ret['channel-%d' % a] = data['wifiNetworkList'][a]['channel']
            ret['communicationmode-%d' % a] = data['wifiNetworkList'][a]['communicationMode']
            ret['dbm-%d' % a] = data['wifiNetworkList'][a]['signalStrength']['dBm']
            ret['encryptiontype-%d' % a] = data['wifiNetworkList'][a]['encryptionType']
            ret['authenticationMode-%d' % a] =  data['wifiNetworkList'][a]['authenticationMode']
            try:
                ret['bssid-%d' % a] = data['wifiNetworkList'][a]['bssid']
            except KeyError:
                log.debug("Bssid not present in network -%s" %data['wifiNetworkList'][a]['ssid'])
                ret['bssid-%d' % a] = None

            try:
                ret['signalstrength-%d' % a] =  int(data['wifiNetworkList'][a]['signalStrength']['signalStrength'])
            except KeyError:
                ret['signalstrength-%d' % a] =  1
            try:
                ret['wpaVersionPreference-%d' % a] =  data['wifiNetworkList'][a]['wpaVersion']
            except KeyError:
                ret['wpaVersionPreference-%d' % a] =  None
            if ret['signalstrengthmax'] < int(ret['signalstrength-%d' % a]):
                ret['signalstrengthmax'] = int(ret['signalstrength-%d' % a])
            if ret['signalstrengthmin'] > int(ret['signalstrength-%d' % a]):
                ret['signalstrengthmin'] = int(ret['signalstrength-%d' % a])
    return ret

def getIPConfiguration(dev, adapterName):
    global hostname
    data, respcode = http_get_req(dev, CDM_ADP_CONF)
    if not(respcode == HTTP_OK):
        log.debug("get CDM_ADP_CONF Request Failed With Response Code %d" % respcode)
        return
    data = json.loads(data.strip())
    data = ast.literal_eval(json.dumps(data))
    log.debug("get CDM_ADP_CONF returned %s "%data)
    try:
        if data["wifi0"]["ipv4"]["enabled"] == "true":
            log.debug("wifi0 is enabled")
            adapter = "wifi0"
        else:
            if data["wifi1"]["ipv4"]["enabled"] == "true":
                log.debug("Wifi1 is enabled")
                adapter = "wifi1"
            else:
                log.debug("No wifi adapter found")
                return
    except KeyError:
        log.debug("No wifi adapter found")
        return
    ip = data[adapter]['ipv4']['address']['ip']
    subnetmask = data[adapter]['ipv4']['address']['subnet']
    gateway = data[adapter]['ipv4']['address']['gateway']
    pridns = data[adapter]['ipv4']['dnsServer']['primary']['address']
    sec_dns = data[adapter]['ipv4']['dnsServer']['secondary']['address']
    hostname = data[adapter]['identity']['hostname']['name']
    addressmode = data[adapter]['ipv4']['address']['requestedConfigMethod']
    return ip, hostname, addressmode, subnetmask, gateway, pridns, sec_dns


def associate(dev, wpaVersionPreference, ssid, authenticationMode, security, key):
    if authenticationMode == 'wpaOrWpa2':
        authenticationMode = 'auto'
    ret= {}

    data, respcode = http_get_req(dev, CDM_WIRELESS_CONFIG)
    if not(respcode == HTTP_OK):
        log.error("get CDM_WIRELESS_CONFIG Request Failed With Response Code %d" % respcode)
        return
    data = json.loads(data.strip())
    data = ast.literal_eval(json.dumps(data))
    log.debug("get CDM_WIRELESS_CONFIG returned . %s"%data)
    del data['version']
    

    preferredProfile=data['preferredProfile']
    if preferredProfile not in data:
        data[preferredProfile] = {}
    data[preferredProfile]['authenticationMode'] = authenticationMode
    data[preferredProfile]['encryptionType'] = security
    data[preferredProfile]['ssid'] = ssid
    data[preferredProfile]['wpaVersionPreference'] = wpaVersionPreference
    data[preferredProfile]['passPhrase'] = key
        
    data, respcode = http_patch_req(dev, CDM_WIRELESS_CONFIG, data)
    if not(respcode == HTTP_NOCONTENT):
        log.debug("patch CDM_WIRELESS_CONFIG Request Failed With Response Code %d" % respcode)
        return

    if not(eth_connect_check(dev)):
        log.debug("wifi not connected, remove ethernet and try")

    return ret


def getVSACodes(dev, adapterName):
    ret = []
    return ret  

def getSignalStrength(dev, adapterName, ssid, adaptor_id=0):
    ss_max, ss_min, ss_val, ss_dbm = 5, 0, 0, -200
    return  ss_max, ss_min, ss_val, ss_dbm

def getCryptoSuite(dev, adapterName):
    alg, mode, secretid = '', '', ''
    return  alg, mode, secretid

def checkAuthrequired(dev):
    result = False
    _data, respcode = http_get_req(dev, CDM_ADP_CONF)
    if respcode in [HTTP_UNAUTHORIZED]:
        result = True
    return result
    