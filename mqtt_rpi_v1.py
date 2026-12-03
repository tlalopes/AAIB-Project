# -*- coding: utf-8 -*-
"""
Created on Thu Dec  3 12:08:25 2026

@author: Lenovo
"""

# -*- coding: utf-8 -*-
# Speech_Recognition_MQTT_RPI.py

print("Program initializing. Be patient.")

# imports
import os
import glob
import pickle
import time
import threading as th
import numpy as np
import librosa
import tsfel
import Orange
import paho.mqtt.client as mqtt

# configuration (must match training script)
fs = 22050
lpc_order = 12
broker = "192.168.1.98"  # MQTT broker IP

model_path = os.path.join("model_v2", "model_v2.pkcls")
audio_folder = os.path.join("áudios segmentação manual", "áudios segmentação manual")

# shared state for MQTT commands
audio_n = -1
topic_sub = ""
topic_pub = ""


# MQTT Thread Function
def MQTT_TH(client):
    def on_connect(client, userdata, flags, rc):
        print("\tMQTT connected with result code " + str(rc))
        client.subscribe(topic_sub + "/#")

    def on_message(client, userdata, msg):
        global audio_n
        payload = msg.payload.decode("utf-8", errors="ignore").strip()
        print("   --> " + msg.topic + " " + payload)
        if payload.isdigit():
            audio_n = int(payload)  # index of audio track
        else:
            audio_n = -2  # -2 terminates the program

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


def extract_features(s, fs, required_names, lpc_order=12):
    """Extracts only the features required by the loaded Orange model, in exact order."""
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


def List_Audio_Files():
    wav_files = sorted(glob.glob(os.path.join(audio_folder, "**", "*.wav"), recursive=True))
    if not wav_files:
        raise FileNotFoundError(f"No .wav files found inside '{audio_folder}'")

    print("\n".join(f"{idx} -> {path}" for idx, path in enumerate(wav_files)))
    return wav_files


def Classify(wav_files, idx, model, required_features, classes, input_domain):
    selected_file = wav_files[idx]
    print(f"\nLoading: {selected_file}")

    # load audio and trim silence (matching training)
    signal, sr = librosa.load(selected_file, sr=fs, mono=True)
    s, _ = librosa.effects.trim(signal, top_db=25)
    if len(s) < 2048:
        s = signal

    feature_row = extract_features(s, fs, required_features, lpc_order)

    # wrap single row in an Orange Table
    x = np.array([feature_row], dtype=float)
    data_table = Orange.data.Table.from_numpy(input_domain, x)

    # predict class and probabilities
    pred_idx = int(model(data_table)[0])
    pred_probs = model(data_table, model.Probs)[0]

    predicted_class = classes[pred_idx]
    predicted_confidence = float(pred_probs[pred_idx])

    prob_str = ", ".join(f"{cls}: {p:.1%}" for cls, p in zip(classes, pred_probs))
    print(f"Predicted class: {predicted_class}  [{prob_str}]")
    print("Stored prediction:", predicted_class)
    return predicted_class, predicted_confidence


# Main
if __name__ == "__main__":
    # Load Orange model and list wav files before opening MQTT
    model, required_features, classes, input_domain = Model_Load()
    wav_files = List_Audio_Files()

    # Start MQTT connection
    client = MQTT_Connect()

    print("\nProgram Ready to receive MQTT commands")
    while True:
        if audio_n != -1:
            current_n = audio_n
            audio_n = -1  # reset immediately so new messages during Classify aren't lost

            if current_n == -2:
                print("Program terminated")
                client.publish(topic_pub, "Program terminated")
                break
            elif 0 <= current_n < len(wav_files):
                predicted_class, predicted_confidence = Classify(
                    wav_files, current_n, model, required_features, classes, input_domain
                )
                client.publish(topic_pub, f"Prediction = {predicted_class}")
            else:
                print("ERROR - Audio n file does not exist")
                client.publish(topic_pub, "ERROR - Audio n file does not exist")

        time.sleep(0.1)

    client.disconnect()
    print("Program Exit")