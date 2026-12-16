

import sounddevice as sd
from scipy.io.wavfile import write
import os
import numpy as np

# Configurações
duracao = 3
frequencia = 48000
#acordes = ["Do", "Re", "Mi", "Fa", "Sol", "La", "Si"]

# Pasta para guardar as gravações
#pasta = "gravacoes"
pasta= "direita"
os.makedirs(pasta, exist_ok=True)

print(sd.query_devices())
print("Microfone predefinido:", sd.default.device)

while True:

    input("\nPressiona Enter para iniciar a gravação!")

    print("A gravar durante 3 segundos")

    # Gravar áudio
    gravacao = sd.rec(
        int(duracao * frequencia),
        samplerate=frequencia,
        channels=1,
        dtype="int16"
    )

    sd.wait()  # Aguarda até terminar a gravação

    print("A gravação terminou")

    # Calcular RMS e amplitude máxima (escala de 0 a 1)
    sinal = gravacao.flatten().astype(np.float32) / 32768.0
    rms = np.sqrt(np.mean(sinal**2))
    amplitude_max = np.max(np.abs(sinal))

    print(f"RMS: {rms:.6f}")
    print(f"Amplitude máxima: {amplitude_max:.6f}")
    # Pedir categoria
    #print("\nCategorias:", ", ".join(acordes))

    #categoria = input("Qual é o acorde gravado? ").strip().capitalize()

    #while categoria not in acordes:
    #    categoria = input("Categoria inválida. Tenta novamente: ").strip().capitalize()

    # Criar pasta para cada acorde
    #pasta_acorde = os.path.join(pasta, categoria)
    #os.makedirs(pasta_acorde, exist_ok=True)

    # Nome do ficheiro
    #numero = 1

    #while os.path.exists(os.path.join(pasta_acorde, f"{categoria}_{numero}.wav")):
    #    numero += 1

    #ficheiro = os.path.join(pasta_acorde, f"{categoria}_{numero}.wav")

    # Guardar gravação
    #write(ficheiro, frequencia, gravacao)

    #print(f"Gravação guardada: {ficheiro}")

    #continuar = input("\nProceder à gravação de outro acorde? (s/n): ")

    #if continuar.lower() != "s":
    #    break

#print("\nAquisição terminada!")

    # Guardar a gravação
    numero = 1
    while os.path.exists(os.path.join(pasta, f"direita_{numero}.wav")):
        numero += 1

    ficheiro = os.path.join(pasta, f"direita_{numero}.wav")
    write(ficheiro, frequencia, gravacao)
    print(f"Gravação guardada: {ficheiro}")

    continuar = input("\nGravar novamente? (s/n): ")
    if continuar.lower() != "s":
        break

print("\nAquisição terminada!")
