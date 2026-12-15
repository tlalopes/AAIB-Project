# -*- coding: utf-8 -*-
"""
Created on Fri Dec 11 16:18:53 2026

@author: Lenovo
"""

# -*- coding: utf-8 -*-
# mqtt_rpi_v2.py

print("Espera uma beca, o program tá starting pookie.")

# imports
import os
import json
import time
import pickle
import sounddevice as sd
from scipy.io import wavfile
import threading as th
import numpy as np
import librosa
import tsfel
import Orange
import paho.mqtt.client as mqtt

# configuration
duration = 3
fs_record = 48000
fs = 48000
lpc_order = 12
broker = "192.168.1.98"  # MQTT broker IP

model_path = os.path.join("model_v8", "model_svm.pkcls")
audio_file = "output.wav"

"""
#rejection
min_rms = 0.01 ? - silencio
confidence_threshold = 0.65 ? - probabilidade minima para considerar a deteção correta
margin_threshold = 0.20 - diferença de probabilidade entre os 2 mais prováveis
"""

# shared state for MQTT commands
mqtt_cmd = ""
acquiring = False
topic_sub = ""
topic_pub = ""


# MQTT Thread Function
def MQTT_TH(client):
    def on_connect(client, userdata, flags, rc):
        print("\tMQTT connected with result code " + str(rc))
        client.subscribe(topic_sub + "/#")

    def on_message(client, userdata, msg):
        global mqtt_cmd, acquiring
        payload = msg.payload.decode("utf-8", errors="ignore").strip().lower()
        print("   --> " + msg.topic + " " + payload)
        if payload == "start":
            acquiring = True
            mqtt_cmd = "start"
        elif payload == "stop":
            acquiring = False
            mqtt_cmd = "stop"
        elif payload == "a":
            mqtt_cmd = "a"
        elif payload == "q":
            acquiring = False
            mqtt_cmd = "q"

    print("Initializing MQTT")
    client.on_connect = on_connect
    client.on_message = on_message
    client.connect(broker, 1883, 60)
    client.loop_forever()
    print("MQTT link ended")


def MQTT_Connect():
    global topic_sub
    global topic_pub

    topic_prefix = "AAIB/"
    topic = input("topic to be used: ")
    topic_sub = topic_prefix + topic + "/cmd"
    topic_pub = topic_prefix + topic + "/data"
    print("Subscribe topic: " + topic_sub)
    print("Publish topic: " + topic_pub)

    print("\tMQTT starting")
    client = mqtt.Client()
    mqtt_th = th.Thread(target=MQTT_TH, args=[client])
    mqtt_th.start()
    return client

# enviar o output para o PC ?
def publish_json(client, payload_dict):
    client.publish(topic_pub, json.dumps(payload_dict))
    
def Model_Load():
    with open(model_path, "rb") as model_file:
        model = pickle.load(model_file)

    raw_attrs = (
        model.original_domain.attributes
        if getattr(model, "original_domain", None) is not None
        else model.domain.attributes
    )
    required_features = [var.name for var in raw_attrs]
    classes = list(model.domain.class_var.values)
    input_domain = Orange.data.Domain(raw_attrs)

    print(f"Loaded model: {model.name}")
    print(f"Expected features ({len(required_features)}): {required_features}")
    print(f"Classes: {classes}\n")
    return model, required_features, classes, input_domain

def extract_features(s, fs, required_names, lpc_order=12):
    req_set = set(required_names)
    vals = {}

    # librosa spectral & time-domain features
    if "spectral_centroid_mean" in req_set:
        vals["spectral_centroid_mean"] = float(np.mean(librosa.feature.spectral_centroid(y=s, sr=fs)))
    if "spectral_bandwidth_mean" in req_set:
        vals["spectral_bandwidth_mean"] = float(np.mean(librosa.feature.spectral_bandwidth(y=s, sr=fs)))
    if "spectral_rolloff_mean" in req_set:
        vals["spectral_rolloff_mean"] = float(np.mean(librosa.feature.spectral_rolloff(y=s, sr=fs)))
    if "energy_rms_mean" in req_set:
        vals["energy_rms_mean"] = float(np.mean(librosa.feature.rms(y=s)))
    if "pitch_mean" in req_set:
        vals["pitch_mean"] = float(np.nanmean(librosa.yin(y=s, fmin=50, fmax=500)))
    if "zero_crossing_mean" in req_set:
        vals["zero_crossing_mean"] = float(np.mean(librosa.feature.zero_crossing_rate(y=s)))

    # mfcc coefficients
    if any(name.startswith("mfcc_") for name in req_set):
        mfccs = librosa.feature.mfcc(y=s, sr=fs, n_mfcc=13)
        mfccs_means = np.mean(mfccs, axis=1)
        for i in range(1, 14):
            vals[f"mfcc_{i}_mean"] = float(mfccs_means[i - 1])

    # linear prediction coefficients
    if any(name.startswith("lpc_") for name in req_set):
        lpc_coeffs = librosa.lpc(y=s, order=lpc_order)
        for i in range(1, lpc_order + 2):
            vals[f"lpc_{i}"] = float(lpc_coeffs[i - 1])

    # tsfel spectral features
    if "tsfel_spec_decrease" in req_set:
        vals["tsfel_spec_decrease"] = float(tsfel.feature_extraction.features.spectral_decrease(s, fs))
    if "tsfel_spec_kurtosis" in req_set:
        vals["tsfel_spec_kurtosis"] = float(tsfel.feature_extraction.features.spectral_kurtosis(s, fs))
    if "tsfel_spec_skewness" in req_set:
        vals["tsfel_spec_skewness"] = float(tsfel.feature_extraction.features.spectral_skewness(s, fs))
    if "tsfel_spec_slope" in req_set:
        vals["tsfel_spec_slope"] = float(tsfel.feature_extraction.features.spectral_slope(s, fs))
    if "tsfel_spec_spread" in req_set:
        vals["tsfel_spec_spread"] = float(tsfel.feature_extraction.features.spectral_spread(s, fs))
    if "tsfel_spec_variation" in req_set:
        vals["tsfel_spec_variation"] = float(tsfel.feature_extraction.features.spectral_variation(s, fs))

    return [vals[name] for name in required_names]

def record_audio():
    print("gravando sua voiz linda bebê")
    audio = sd.rec(int(duration * fs_record), samplerate=fs_record, channels=1, dtype="int16")
    sd.wait()
    wavfile.write(audio_file, fs_record, audio)
    print("sua voiz foi gravada baby")

def Classify(model, required_features, classes, input_domain):

    # load audio and trim silence (matching training)
    signal, sr = librosa.load(audio_file, sr=fs, mono=True)
    
    s, _ = librosa.effects.trim(signal, top_db=25)
    if len(s) < 2048:
        s = signal
        
    """
    #rejection
    
    rms_val = float(np.mean(librosa.feature.rms(y=s)))
    if rms_val < min_rms:
        return {
            "type" : "prediction",
            #"command" : "Rejected",
            "predicted_class" : None,
            "predicted_confidence": 0.0,
            #"rejected" : True,
            #"reason": f"muito baixinho pookie, fala mais alto (rms={rms_val:.4f})",
            #"rms": round(rms_val, 5),
            #"probabilidades": {cls:0.0 for cls in classes},
            "timestamp": time.time()
            }
    """

    feature_row = extract_features(s, fs, required_features, lpc_order)

    # wrap single row in an Orange Table
    x = np.array([feature_row], dtype=float)
    data_table = Orange.data.Table.from_numpy(input_domain, x)

    # predict class and probabilities
    pred_idx = int(model(data_table)[0])
    pred_probs = model(data_table, model.Probs)[0]

    predicted_class = classes[pred_idx]
    predicted_confidence = float(pred_probs[pred_idx])
    
    """
    
    sorted_probs = np.sort(pred_probs)
    margin = float(sorted_probs[-1] - sorted_probs[-2]) if len(sorted_probs) > 1 else predicted_confidence

    rejected = False
    reason = ""
    if predicted_confidence < confidence_threshold:
        rejected = True
        reason = f"low confidence ({predicted_confidence:.1%})"
    elif margin < margin_threshold:
        rejected = True
        reason = f"previsão ambígua (margin = {margin:.1%})"
        
    command = "Rejected" if rejected else predicted_class
    probs_dict = {cls: round(float(p), 4) for cls, p in zip (classes, pred_probs)}
    
    """
    return{
        "type" : "prediction",
        #"command" : command,
        "predicted_class" : predicted_class,
        "predicted_confidence": round(predicted_confidence, 4),
        #"rejected" : rejected,
        #"reason": reason,
        #"rms": round(rms_val, 5),
        #"probabilidades": probs_dict,
        "timestamp": time.time()
        }

# Main
if __name__ == "__main__":
    # Load Orange model and list wav files before opening MQTT
    model, required_features, classes, input_domain = Model_Load()

    # Warm-up do librosa/Numba para não bloquear a 1ª aquisição
    print("A aquecer o extrator de features...")
    dummy_signal = (np.random.randn(fs) * 0.01).astype(np.float32)
    extract_features(dummy_signal, fs, required_features, lpc_order)
    print("Warm-up concluído!")
    
    # Start MQTT connection
    client = MQTT_Connect()

    print("\nProgram Ready to receive MQTT commands (start / stop / a / q)")
    while True:
        cmd = mqtt_cmd
        if cmd in ("a", "start", "stop", "q"):
            mqtt_cmd = ""

        if cmd == "q":
            publish_json(client, {"type": "status", "status": "terminated"})
            print("program terminated")
            break

        if cmd == "stop":
            publish_json(client, {"type": "status", "status": "stopped"})
            print("acquisition stopped.")

        if cmd == "start":
            publish_json(client, {"type": "status", "status": "started"})
            print("continuous acquisition started.")

        if cmd == "a" or acquiring:
            publish_json(client, {"type": "status", "status": "recording"})
            record_audio()

            # if user sent 'stop' or 'q' while recording, skip publishing a late command
            if mqtt_cmd in ("stop", "q"):
                continue

            result = Classify(model, required_features, classes, input_domain)
            print(
                #f"result: {result['command']} | raw={result['predicted_class']} "
                #f"| conf={result['predicted_confidence']:.1%} | rms={result['rms']} | {result['reason']}"
                f"result: {result['predicted_class']} | conf={result['predicted_confidence']:.1%}"
            )
            publish_json(client, result)

        time.sleep(0.1)

    client.disconnect()
    print("Program Exit")