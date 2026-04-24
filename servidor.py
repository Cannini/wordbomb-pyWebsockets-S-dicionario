import asyncio
import websockets
import json
import random

jogadores_conectados = {} 
jogadores_lista = []      
jogo_em_andamento = False
turno_atual_index = 0
silaba_atual = ""
tempo_restante = 15 # A bomba começa com 15 segundos!
bomba_task = None

silabas_disponiveis = ["CA", "MA", "PA", "BA", "LA", "DE", "RO", "TE", "VI", "NO", "SA", "TU", "DO", "FA", "GE"]

async def avisar_todos_jogadores():
    nomes = list(jogadores_conectados.values())
    mensagem = json.dumps({
        "tipo": "atualizacao_jogadores",
        "jogadores": nomes,
        "jogo_em_andamento": jogo_em_andamento
    })
    for ws in jogadores_conectados:
        try: await ws.send(mensagem)
        except: pass

async def loop_da_bomba():
    global jogo_em_andamento, tempo_restante, turno_atual_index, jogadores_lista
    
    while jogo_em_andamento:
        await asyncio.sleep(1) # Espera 1 segundo real
        tempo_restante -= 1
        
        # Envia o "TICK" da bomba com o tempo atual para todos
        mensagem_tick = json.dumps({"tipo": "tick", "tempo": tempo_restante})
        for ws in jogadores_conectados:
            try: await ws.send(mensagem_tick)
            except: pass
        
        # Se o tempo acabou: EXPLOSÃO!
        if tempo_restante <= 0:
            ws_eliminado = jogadores_lista[turno_atual_index]
            nome_eliminado = jogadores_conectados[ws_eliminado]
            print(f"KABOOM! {nome_eliminado} explodiu.")
            
            # Avisa todos da explosão
            msg_explosao = json.dumps({"tipo": "explosao", "eliminado": nome_eliminado})
            for ws in jogadores_conectados:
                try: await ws.send(msg_explosao)
                except: pass
            
            # Remove o jogador da lista de turnos (mas ele continua conectado assistindo)
            jogadores_lista.pop(turno_atual_index)
            
            # Verifica se sobrou só 1 jogador (Vitória)
            if len(jogadores_lista) == 1:
                vencedor_ws = jogadores_lista[0]
                vencedor_nome = jogadores_conectados[vencedor_ws]
                msg_fim = json.dumps({"tipo": "fim_de_jogo", "vencedor": vencedor_nome})
                
                for ws in jogadores_conectados:
                    try: await ws.send(msg_fim)
                    except: pass
                
                jogo_em_andamento = False
                
                # Reinicia a lista de turnos com todos que estão no servidor para a próxima partida
                jogadores_lista.clear()
                for w in jogadores_conectados:
                    jogadores_lista.append(w)
                    
                await avisar_todos_jogadores()
                break # Sai do loop da bomba
                
            else:
                # Se ainda tem mais de 1 jogador, ajusta o índice e sorteia nova sílaba
                if turno_atual_index >= len(jogadores_lista):
                    turno_atual_index = 0
                await enviar_nova_rodada()

async def enviar_nova_rodada():
    global jogo_em_andamento, turno_atual_index, silaba_atual, tempo_restante
    
    if len(jogadores_lista) == 0:
        jogo_em_andamento = False
        return

    silaba_atual = random.choice(silabas_disponiveis)
    tempo_restante = 15 # Restaura o tempo da bomba!
    
    ws_da_vez = jogadores_lista[turno_atual_index]
    nome_da_vez = jogadores_conectados[ws_da_vez]

    mensagem = json.dumps({
        "tipo": "nova_rodada",
        "silaba": silaba_atual,
        "jogador_da_vez": nome_da_vez
    })

    for ws in jogadores_conectados:
        try: await ws.send(mensagem)
        except: pass

async def lidar_com_cliente(websocket):
    global jogo_em_andamento, turno_atual_index, bomba_task
    
    try:
        async for mensagem_texto in websocket:
            dados = json.loads(mensagem_texto)
            
            if dados.get("tipo") == "entrar":
                nome = dados.get("nome")
                jogadores_conectados[websocket] = nome
                
                # Só entra na lista de turnos se o jogo ainda não tiver começado
                if not jogo_em_andamento:
                    jogadores_lista.append(websocket)
                    
                await avisar_todos_jogadores()
                
            elif dados.get("tipo") == "iniciar_jogo":
                if not jogo_em_andamento and len(jogadores_lista) >= 2:
                    jogo_em_andamento = True
                    turno_atual_index = 0 
                    await enviar_nova_rodada()
                    # Inicia a "Task" da bomba rodando em segundo plano!
                    bomba_task = asyncio.create_task(loop_da_bomba())
                elif len(jogadores_lista) < 2:
                    await websocket.send(json.dumps({"tipo": "erro", "mensagem": "É preciso pelo menos 2 jogadores!"}))

            elif dados.get("tipo") == "tentativa_palavra":
                if not jogo_em_andamento: return
                
                # Segurança contra erros se a lista mudar de tamanho rapidamente
                if len(jogadores_lista) > 0 and turno_atual_index < len(jogadores_lista):
                    ws_da_vez = jogadores_lista[turno_atual_index]
                    
                    if websocket == ws_da_vez:
                        palavra = dados.get("palavra", "").upper()
                        
                        if silaba_atual in palavra:
                            turno_atual_index = (turno_atual_index + 1) % len(jogadores_lista)
                            await enviar_nova_rodada() # A bomba reseta automaticamente aqui!
                        else:
                            await websocket.send(json.dumps({
                                "tipo": "erro_jogada",
                                "mensagem": f"A palavra precisa conter a sílaba {silaba_atual}!"
                            }))

    except websockets.exceptions.ConnectionClosed:
        pass
    finally:
        if websocket in jogadores_conectados:
            jogadores_conectados.pop(websocket)
            if websocket in jogadores_lista:
                jogadores_lista.remove(websocket)
            
            # Tratamento caso alguém feche a aba no meio do jogo
            if jogo_em_andamento:
                if len(jogadores_lista) == 1:
                    jogo_em_andamento = False
                elif len(jogadores_lista) > 1 and turno_atual_index >= len(jogadores_lista):
                    turno_atual_index = 0
                    
            await avisar_todos_jogadores()

async def main():
    print("Servidor da Bomba iniciado! Aguardando vítimas...")
    async with websockets.serve(lidar_com_cliente, "localhost", 8765):
        await asyncio.Future()

if __name__ == "__main__":
    asyncio.run(main())