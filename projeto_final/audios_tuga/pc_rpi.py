# -*- coding: utf-8 -*-
# pc_rpi.py

import streamlit as st

#from streamlit.runtime.scriptrunner.script_run_context import add_script_run_ctx
from streamlit.runtime.scriptrunner import add_script_run_ctx
import threading as th
import paho.mqtt.client as mqtt
import json
from pathlib import Path

def load_css(file):
    path = Path(__file__).parent / file
    st.markdown(f"<style>{path.read_text(encoding='utf-8')}</style>", unsafe_allow_html=True)

#MQTT Thread Function
def MQTT_TH(client):

    #MQTT
    # The callback for when the client receives a CONNACK response from the server.
    def on_connect(client, userdata, flags, rc):
        print("Connected with result code "+str(rc))
        # Subscribing in on_connect() means that if we lose the connection and
        # reconnect then subscriptions will be renewed.
        client.subscribe(st.session_state['MyData']['TopicSub'])
        st.session_state['MyData']['MQTT_connected'] = True
        st.session_state['MyData']['MQTT_update'] = True
    
    #callback when the client receives disconnect
    def on_disconnect(client, userdata, rc):
        print("Disconnected with result code "+str(rc))
        st.session_state['MyData']['MQTT_connected'] = False
        st.session_state['MyData']['MQTT_update'] = True
    
    # The callback for when a PUBLISH message is received from the server.
    def on_message(client, userdata, msg):
        print(msg.topic)
        #store topic and message in session state
        st.session_state['MyData']['Topic'] = msg.topic
        st.session_state['MyData']['Message'] = msg.payload.decode()  # decode once here
        st.session_state['MyData']['MQTT_update'] = True
        
        try:
            data = json.loads(msg.payload.decode())
        except json.JSONDecodeError:
            return
        
        msg_type = data.get("type")
        if msg_type == "status":
            st.session_state['MyData']["rpi_status"] = data.get("status", "")
        elif msg_type == "prediction":
            st.session_state['MyData']["rpi_status"] = "idle"
            st.session_state['MyData']["last_prediction"] = data
            st.session_state['MyData']["pending_predictions"].append(data)
            st.session_state['MyData']["needs_rerun"] = True

    print('Incializing MQTT')
    client.on_connect = on_connect
    client.on_disconnect = on_disconnect
    client.on_message = on_message
    try:
        client.connect(st.session_state['MyData']['Broker'], 1883, 60)
        client.loop_forever()
    except Exception as exc:
        print("MQTT connection error:", exc)
        st.session_state['MyData']['MQTT_connected'] = False
    print('MQTT link ended')

@st.fragment(run_every=0.5)
def mostrar_mqtt():
    #stores states of variables between page refresh
    #data that the progrma uses
    #st.session_state works as an global variable
    if 'MyData' not in st.session_state:
        st.session_state['MyData'] = {
            'MQTT_connected': False,
            'MQTT_update': False,
            'Broker':'192.168.1.98',
            'TopicSub':'AAIB/projeto/data',
            'topic': "AAIB/projeto/cmd",
            'Topic':'',
            'Message':'',
            'rpi_status': 'idle',
            'last_prediction': None,
            'pending_predictions' : [],
            'needs_rerun': False,
        }
    
    if st.session_state['MyData']['needs_rerun']:
        st.session_state['MyData']['needs_rerun'] = False
        st.rerun()

    #### Page design starts here
    st.title("Conexão RPI")
    
    #MQTT configuration
    st.session_state['MyData']['Broker'] = st.text_input('MQTT Broker: ', value='192.168.1.98')
    st.session_state['MyData']['TopicSub'] = st.text_input('Tópico Subscrito: ', value=st.session_state['MyData']["TopicSub"])
    st.session_state['MyData']['topic'] = st.text_input('Tópico para publicar: ', value=st.session_state['MyData']["topic"])
    
    #MQTT button to connect/disconnect
    if st.session_state['MyData']['MQTT_connected']:
        st.success("MQTT Conectado")
        if st.button('MQTT Desconectar'):
            st.session_state.mqttClient.disconnect()
    else:
        st.warning("MQTT Desconectado")
        if st.button('MQTT Conectar'):
            client = mqtt.Client()
            thread = th.Thread(target=MQTT_TH, args=[client])
            add_script_run_ctx(thread)
            st.session_state.mqttClient = client
            st.session_state.mqttThread = thread 
            thread.start() #starts thread that controls MQTT
    
    #aqcuisition

def aquisition():
    
    menu1 = st.container()
    
    menu1.subheader("Controlos")
    disabled = not st.session_state['MyData']["MQTT_connected"]
    
    menu1_1 = menu1.container(horizontal=True, key="btn_control_but")
    
    if menu1_1.button('Start', disabled=disabled):
        topic = st.session_state['MyData']['topic']
        st.session_state.mqttClient.publish(topic, 'start')
        
    if menu1_1.button('Stop', disabled=disabled):
        topic = st.session_state['MyData']['topic']
        st.session_state.mqttClient.publish(topic, 'stop')
        
 
    
    #display messages received in subscribed topic
    menu2 = st.container(horizontal= False)
    menu2.subheader("Estado RPI")
    menu2.write(f"Estado: '{st.session_state['MyData']['rpi_status']}'")
    #st.text('Message: ' + st.session_state['MyData']['Message'])
    
    #last_pred = st.session_state['MyData']['last_prediction']
    #if last_pred:
       # pred_class = last_pred.get("predicted_class")
        #conf = last_pred.get("predicted_confidence", 0.0)
      #  if last_pred.get("rejected") or not pred_class:
       #     st.error(f"Rejeitado: {last_pred.get('reason', 'invalid command')}")
        #else:
           #st.info(f"Último comando: {pred_class} ({conf:.1%})")
            
            
    if st.session_state['MyData']['needs_rerun']:
        st.session_state['MyData']['needs_rerun'] = False
        st.rerun(scope="app")  # <-- adicionar scope="app"