
import os
import re
import json
import hashlib
import html
import time
from pathlib import Path

import feedparser
import requests

# ==========================================
# CONFIGURACAO
# ==========================================

TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
CHAT_ID = os.getenv("TELEGRAM_CHANNEL_ID")

ARQUIVO_HISTORICO = Path("data/publicadas.json")
LIMITE_POR_EXECUCAO = 5

# ==========================================
# FONTES RSS - GOOGLE NOTICIAS
# ==========================================

FEEDS_MANAUS = [
    "https://news.google.com/rss/search?q=vagas+TI+Manaus&hl=pt-BR&gl=BR&ceid=BR:pt-419",
    "https://news.google.com/rss/search?q=estagio+programacao+Manaus&hl=pt-BR&gl=BR&ceid=BR:pt-419",
    "https://news.google.com/rss/search?q=desenvolvedor+Manaus&hl=pt-BR&gl=BR&ceid=BR:pt-419",
    "https://news.google.com/rss/search?q=emprego+tecnologia+Amazonas&hl=pt-BR&gl=BR&ceid=BR:pt-419",
    "https://news.google.com/rss/search?q=analista+de+sistemas+Manaus&hl=pt-BR&gl=BR&ceid=BR:pt-419",
    "https://news.google.com/rss/search?q=jovem+aprendiz+TI+Manaus&hl=pt-BR&gl=BR&ceid=BR:pt-419",
]

FEEDS_REMOTOS = [
    "https://news.google.com/rss/search?q=vaga+TI+remoto+Brasil&hl=pt-BR&gl=BR&ceid=BR:pt-419",
    "https://news.google.com/rss/search?q=estagio+tecnologia+home+office&hl=pt-BR&gl=BR&ceid=BR:pt-419",
    "https://news.google.com/rss/search?q=desenvolvedor+remoto+Brasil&hl=pt-BR&gl=BR&ceid=BR:pt-419",
    "https://news.google.com/rss/search?q=programador+home+office&hl=pt-BR&gl=BR&ceid=BR:pt-419",
    "https://news.google.com/rss/search?q=analista+de+dados+remoto&hl=pt-BR&gl=BR&ceid=BR:pt-419",
    "https://news.google.com/rss/search?q=jovem+aprendiz+remoto+tecnologia&hl=pt-BR&gl=BR&ceid=BR:pt-419",
]

# ==========================================
# FILTROS
# ==========================================

PALAVRAS_RELEVANTES = [
    "desenvolvedor",
    "desenvolvedora",
    "programador",
    "programadora",
    "programacao",
    "programação",
    "software",
    "tecnologia",
    "tecnologias",
    "estagio",
    "estágio",
    "ti",
    "python",
    "java",
    "javascript",
    "backend",
    "back-end",
    "frontend",
    "front-end",
    "full stack",
    "fullstack",
    "dados",
    "data science",
    "cientista de dados",
    "analista de sistemas",
    "analista de dados",
    "suporte tecnico",
    "suporte técnico",
    "infraestrutura",
    "ciberseguranca",
    "cibersegurança",
    "seguranca da informacao",
    "segurança da informação",
    "machine learning",
    "inteligencia artificial",
    "inteligência artificial",
    "computacao",
    "computação",
    "devops",
    "qa",
    "teste de software",
    "tester",
    "web",
    "aplicativos",
    "engenharia de software",
    "jovem aprendiz",
    "trainee",
]

PALAVRAS_EXCLUIDAS = [
    "curso gratuito",
    "curso online",
    "curso de",
    "tutorial",
    "evento de tecnologia",
    "congresso",
    "palestra",
    "workshop",
]

PALAVRAS_MANAUS = [
    "manaus",
    "amazonas",
    "am",
    "zona franca de manaus",
]

PALAVRAS_REMOTO = [
    "remoto",
    "remota",
    "home office",
    "home-office",
    "homeoffice",
    "trabalho remoto",
    "teletrabalho",
    "remote",
    "anywhere",
]

PALAVRAS_PRESENCIAL = [
    "presencial",
    "on-site",
    "onsite",
]

# ==========================================
# LIMPEZA DE TEXTO
# ==========================================

def limpar_texto(texto):
    texto = re.sub(r"<[^>]+>", " ", texto)
    texto = html.unescape(texto)
    texto = re.sub(r"\s+", " ", texto)
    return texto.strip()


def normalizar(texto):
    return limpar_texto(texto).lower()


def relevante(titulo, resumo):
    texto = normalizar(f"{titulo} {resumo}")

    if any(p in texto for p in PALAVRAS_EXCLUIDAS):
        return False

    return any(p in texto for p in PALAVRAS_RELEVANTES)


# ==========================================
# LOCALIZACAO
# ==========================================

def identificar_local(titulo, resumo, tipo_feed):
    texto = normalizar(f"{titulo} {resumo}")

    em_manaus = any(p in texto for p in PALAVRAS_MANAUS)
    remoto = any(p in texto for p in PALAVRAS_REMOTO)
    presencial = any(p in texto for p in PALAVRAS_PRESENCIAL)

    # Vaga explicitamente localizada em Manaus/AM
    if em_manaus:
        return "Manaus"

    # Vaga explicitamente remota
    if remoto:
        return "Remoto"

    # Se for presencial, mas nao indicar Manaus,
    # nao aceita.
    if presencial:
        return None

    # Vagas de feeds de Manaus sem local confirmado
    if tipo_feed == "manaus":
        return None

    # Vagas remotas sem modalidade confirmada
    if tipo_feed == "remoto":
        return None

    return None


# ==========================================
# HISTORICO DE PUBLICACOES
# ==========================================

def carregar_historico():
    if ARQUIVO_HISTORICO.exists():
        try:
            with open(
                ARQUIVO_HISTORICO,
                "r",
                encoding="utf-8"
            ) as arquivo:
                return set(json.load(arquivo))

        except (json.JSONDecodeError, OSError):
            print("Aviso: historico invalido.")

    return set()


def salvar_historico(historico):
    ARQUIVO_HISTORICO.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    with open(
        ARQUIVO_HISTORICO,
        "w",
        encoding="utf-8"
    ) as arquivo:
        json.dump(
            sorted(historico),
            arquivo,
            ensure_ascii=False,
            indent=2
        )


def gerar_id(link):
    return hashlib.sha256(
        link.encode("utf-8")
    ).hexdigest()


# ==========================================
# TELEGRAM
# ==========================================

def publicar(mensagem):
    url = f"https://api.telegram.org/bot{TOKEN}/sendMessage"

    resposta = requests.post(
        url,
        json={
            "chat_id": CHAT_ID,
            "text": mensagem,
            "parse_mode": "HTML",
            "disable_web_page_preview": True,
        },
        timeout=30,
    )

    resposta.raise_for_status()

    dados = resposta.json()

    if not dados.get("ok"):
        raise RuntimeError(
            f"Erro Telegram: {dados}"
        )

    return dados


def formatar_mensagem(titulo, resumo, link, local):
    titulo = html.escape(limpar_texto(titulo))
    resumo = html.escape(limpar_texto(resumo)[:350])
    link = html.escape(link, quote=True)

    if local == "Manaus":
        etiqueta = "📍 Manaus / Amazonas"
    else:
        etiqueta = "🌎 Trabalho remoto"

    mensagem = (
        "💼 <b>NOVA OPORTUNIDADE</b>\n\n"
        f"<b>{titulo}</b>\n\n"
        f"{etiqueta}\n\n"
    )

    if resumo:
        mensagem += f"{resumo}\n\n"

    mensagem += (
        f'🔗 <a href="{link}">Ver oportunidade</a>\n\n'
        "💻 Ciências da Computação | UNINORTE\n"
        "📢 Comunidade independente."
    )

    return mensagem


# ==========================================
# COLETA
# ==========================================

def coletar(feed_urls, tipo_feed):
    encontrados = []

    for feed_url in feed_urls:
        try:
            feed = feedparser.parse(feed_url)

            for item in feed.entries:
                titulo = item.get("title", "").strip()
                link = item.get("link", "").strip()
                resumo = item.get("summary", "")

                if not titulo or not link:
                    continue

                if not relevante(titulo, resumo):
                    continue

                local = identificar_local(
                    titulo,
                    resumo,
                    tipo_feed
                )

                if not local:
                    continue

                encontrados.append({
                    "id": gerar_id(link),
                    "titulo": titulo,
                    "resumo": resumo,
                    "link": link,
                    "local": local,
                })

        except Exception as erro:
            print(f"Erro no feed: {erro}")

    return encontrados


# ==========================================
# EXECUCAO
# ==========================================

def main():
    if not TOKEN or not CHAT_ID:
        raise RuntimeError(
            "Configure TELEGRAM_BOT_TOKEN "
            "e TELEGRAM_CHANNEL_ID."
        )

    historico = carregar_historico()

    print("Buscando vagas em Manaus...")
    vagas_manaus = coletar(
        FEEDS_MANAUS,
        "manaus"
    )

    print("Buscando vagas remotas...")
    vagas_remotas = coletar(
        FEEDS_REMOTOS,
        "remoto"
    )

    todas = vagas_manaus + vagas_remotas

    # Remove duplicatas entre feeds
    unicas = {}

    for vaga in todas:
        unicas[vaga["id"]] = vaga

    # Prioriza Manaus
    vagas = sorted(
        unicas.values(),
        key=lambda vaga: (
            0 if vaga["local"] == "Manaus" else 1
        )
    )

    # Remove vagas ja publicadas
    novas = [
        vaga for vaga in vagas
        if vaga["id"] not in historico
    ]

    novas = novas[:LIMITE_POR_EXECUCAO]

    if not novas:
        print("Nenhuma nova vaga encontrada.")
        return

    for vaga in novas:
        mensagem = formatar_mensagem(
            vaga["titulo"],
            vaga["resumo"],
            vaga["link"],
            vaga["local"],
        )

        try:
            publicar(mensagem)

            historico.add(vaga["id"])
            salvar_historico(historico)

            print(
                f"Publicado: {vaga['titulo']} "
                f"({vaga['local']})"
            )

            time.sleep(2)

        except Exception as erro:
            print(
                f"Falha ao publicar "
                f"{vaga['titulo']}: {erro}"
            )

    print("Automacao finalizada.")


if __name__ == "__main__":
    main()
