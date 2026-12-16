# -*- coding: utf-8 -*-
"""
Created on Thu Nov 12 19:43:32 2026

@author: tomas
"""

import streamlit as st
import random
from pc_rpi import mostrar_mqtt, aquisition
from pathlib import Path
import io
import socket
import qrcode
  
    
def load_css(file):
    path = Path(__file__).parent / file
    st.markdown(f"<style>{path.read_text(encoding='utf-8')}</style>", unsafe_allow_html=True)

DIRECTIONS = {
    "cima": (-1, 0),
    "baixo": (1, 0),
    "esquerda": (0, -1),
    "direita": (0, 1),
}

st.set_page_config(layout="wide")
load_css("style.css")

if "message" not in st.session_state:
    st.session_state.message = ""

if "game_on" not in st.session_state:
    st.session_state.game_on = False


page_placeholder = st.empty()

if not st.session_state.game_on:
    
    with page_placeholder.container(horizontal_alignment="center"):
        border = st.container(border=True, width="content", horizontal_alignment="center")
        border.title("Apanha o Hambúrguer!", text_alignment="center")
      
        border.image("capa2.jpeg", width=800)
        start = border.button("START", key="btn_start", width=400)
    
        if start:
            st.session_state.game_on = True
            st.rerun()

else:
    page_placeholder.empty()
        
    with page_placeholder.container():
        st.title("Apanha o Hambúrguer!", text_alignment="center")
        st.subheader("Alcança o Hambúrguer sem te deixares apanhar por nenhum dos fantasmas!", )
        layout = st.container(horizontal=True)
        N = 10
    
        board = layout.container(border=True, width=700, horizontal_alignment="center", key="board")
    
        with st.sidebar:
           mostrar_mqtt()
           
            
        # Initialize once (only runs on the first execution)
        if "characters" not in st.session_state:
        # Gera todas as coordenadas possíveis (x, y) e sorteia 4 únicas
            all_positions = [(x, y) for x in range(N) for y in range(N)]
            positions = random.sample(all_positions, 5)
    
            st.session_state.characters = {
                "burger":  {"emoji": "🍔", "pos": positions[0]},
                "player1": {"emoji": "🔴", "pos": positions[1]},
                "ghost1": {"emoji": "👻", "pos": positions[2]},
                "ghost2": {"emoji": "👻", "pos": positions[3]},
                "ghost3": {"emoji": "👻", "pos": positions[4]},
                }
        
        if "winner" not in st.session_state:
            st.session_state.winner = None
        
        def stop_rpi():
            if st.session_state.get("MyData", {}).get("MQTT_connected"):
                st.session_state.mqttClient.publish(st.session_state["MyData"]["topic"], "stop")

        def check_ghost_collision():
            player_pos = st.session_state.characters["player1"]["pos"]
            return any(
                char["pos"] == player_pos
                for name, char in st.session_state.characters.items()
                if name.startswith("ghost")
            )   


        def move_ghosts():
            chars = st.session_state.characters
            burger_pos = chars["burger"]["pos"]
            ghost_names = [name for name in chars if name.startswith("ghost")]
            unique_steps = set(DIRECTIONS.values())
            
            for ghost_name in ghost_names:
                gl, gc = chars[ghost_name]["pos"]
                blocked = {burger_pos} | {
                    chars[other]["pos"] for other in ghost_names if other != ghost_name
                }
            
                valid_moves = [
                    (gl + dl, gc + dc)
                    for dl, dc in unique_steps
                    if 0 <= gl + dl < N
                    and 0 <= gc + dc < N
                    and (gl + dl, gc + dc) not in blocked
                ]
            
                if valid_moves:
                    chars[ghost_name]["pos"] = random.choice(valid_moves)

        def move(name, dl, dc):
            if st.session_state.winner:
                return

            p = st.session_state.characters[name]
            l, c = p["pos"]
            nl, nc = l + dl, c + dc

            # Move o player1 se estiver dentro da grelha
            if 0 <= nl < N and 0 <= nc < N:
                p["pos"] = (nl, nc)

                # Chegou ao hambúrguer: player1 ganha
                if p["pos"] == st.session_state.characters["burger"]["pos"]:
                    st.session_state.winner = name
                    st.session_state.message = "Venceste o jogo!"
                    stop_rpi()
                    return

                # Player1 pisou a casa de um fantasma: perde o jogo
                if check_ghost_collision():
                    st.session_state.winner = "ghosts"
                    st.session_state.message = "Game Over! Foste apanhado!"
                    stop_rpi()
                    return

            # Move os fantasmas 1 casa aleatoriamente a cada comando de movimento
            move_ghosts()

           
    
        def process_command(name, text):
            command = text.strip().lower()  # strip() removes spaces and lower() makes it lowercase
            if command in DIRECTIONS:
                dl, dc = DIRECTIONS[command]
                move(name, dl, dc)
            else:
                st.session_state.message = f"Rejeitado: '{text}'"
    
        def on_submit():
            process_command(
                "player1",
                st.session_state.command_input,
            )
    
        
        my_data = st.session_state.get("MyData", {})
        pending = my_data.get("pending_predictions", [])
        
        if pending:
            #active_player = st.session_state.get("sel_character", "player1")
            while pending:
                pred = pending.pop(0)
                if st.session_state.winner:
                    continue
                
                predicted_class = pred.get("predicted_class")
                confidence = pred.get("predicted_confidence", 0.0)
                rejected = pred.get("rejected", False)
                
                #if rejected or not predicted_class:
                  #  reason = pred.get("reason", "low confidence")
                 #   st.session_state.message = f"Rejeitado: ({reason})"
                #else:
                st.session_state.message = (
                        f"Jogador movimentou-se: {predicted_class.upper()} ({confidence:.1%})")
                process_command("player1", predicted_class)
        
        def draw_grid():
            # Map {position: emoji} to know what to draw in each cell
            occupied = {p["pos"]: p["emoji"] for p in st.session_state.characters.values()}
    
            for l in range(N):
                columns = board.columns(N, gap="small")
                for c, col in enumerate(columns):
                    content = occupied.get((l, c), "")
                    col.markdown(
                        f"""<div style="height:3rem; display:flex;
                        align-items:center; justify-content:center;
                        font-size:2rem;">{content}</div>""",
                        unsafe_allow_html=True,
                    )
                    
            if st.session_state.winner == "ghosts":
                board.markdown(
                    "<div class='winner-msg'>Game Over! Foste apanhado!</div>",
                    unsafe_allow_html=True,
                )
            elif st.session_state.winner:
                board.markdown(
                    "<div class='winner-msg'>Venceste o jogo!</div>",
                    unsafe_allow_html=True,
                )
    
        draw_grid()
    
        controls_menu = layout.container()
    
        controls_menu.write(
            "**Regras do jogo:**\n\n"
            "Prime o botão **Start** para começar a aquisição de voz. Prime o botão **Stop** para terminar a aquisição. \n\n"
            "Para te movimentares, basta dizeres a direção para onde queres ir:\n\n"
            "**CIMA, BAIXO, ESQUERDA ou DIREITA**"
        )
    
       
        
        if st.session_state.message:
            controls_menu.info(st.session_state.message)
            
        with controls_menu.container(horizontal=True):
            aquisition()
        
    
    
        quit_ = controls_menu.button("SAIR", key="btn_stop")
    
        if quit_:
            if st.session_state.get("MyData", {}).get("MQTT_connected"):
                topic = st.session_state["MyData"]["topic"]
                st.session_state.mqttClient.publish(topic, "stop")
            if "MyData" in st.session_state:
                st.session_state["MyData"]["pending_predictions"].clear()
            st.session_state.game_on = False
            st.session_state.message = ""
            st.session_state.pop("characters", None)
            st.session_state.winner = None
            st.rerun()
            
        def get_local_ip():
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            try:
                # Não envia dados; serve apenas para descobrir a interface de rede ativa
                s.connect(("8.8.8.8", 80))
                return s.getsockname()[0]
            except Exception:
                return "127.0.0.1"
            finally:
                s.close()

        def gerar_qr_bytes(url: str) -> bytes:
            img = qrcode.make(url)
            buf = io.BytesIO()
            img.save(buf, format="PNG")
            return buf.getvalue()
        
        app_url = f"http://{get_local_ip()}:8501"
        qr_bytes = gerar_qr_bytes(app_url)
        
        # Exemplo no ecrã inicial (dentro do bloco `if not st.session_state.game_on:`):
        controls_menu.image(qr_bytes, caption=f"Jogar no telemóvel: {app_url}", width=200)
                        