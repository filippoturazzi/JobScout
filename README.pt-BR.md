# JobScout

[English](README.md) · **Português** · [Español](README.es.md)

[![CI](https://github.com/filippoturazzi/JobScout/actions/workflows/ci.yml/badge.svg)](https://github.com/filippoturazzi/JobScout/actions/workflows/ci.yml)
[![Docker](https://github.com/filippoturazzi/JobScout/actions/workflows/docker.yml/badge.svg)](https://github.com/filippoturazzi/JobScout/actions/workflows/docker.yml)
![Python 3.12](https://img.shields.io/badge/python-3.12-3776AB)
[![MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)

Descreva em um parágrafo a vaga que você quer. O JobScout procura em vários sites, dá uma nota a
cada vaga comparando com o seu perfil e explica **por que** ela combina ou não com você. Tudo roda
na sua máquina, com a sua própria chave de IA.

![Nota de uma vaga com a explicação e as habilidades que combinam e que faltam](docs/images/detail.pt-BR.png)

## O que ele faz

- **Lê um parágrafo e pergunta o resto.** Nível, modelo de trabalho, local e habilidades saem do seu
  texto; perguntas curtas resolvem o que faltar.
- **Ou começa pelo seu currículo.** Anexe um arquivo PDF, Word, ODT, RTF ou de texto e escolha a vaga
  que procura. Os contatos são removidos na sua máquina antes de a IA ler, e o arquivo não é guardado.
- **Busca em cinco fontes**: Himalayas, Remotive, LinkedIn, Indeed e repositórios brasileiros de vagas
  no GitHub.
- **Explica cada nota**: de 0 a 100, com o motivo, as habilidades que combinam, as que faltam e os
  pontos de atenção.
- **Gasta pouco com IA.** Embeddings descartam as vagas fracas antes de chamar o LLM, e cada busca tem
  um limite fixo.
- **Funciona com o modelo que você tem**: Groq, DeepSeek, Google, OpenAI, Anthropic ou Ollama local.
- **Organiza**: salve, marque como aplicada, descarte, refine a busca e exporte para o Excel.
- **Interface em português e inglês**, com tema claro e escuro.

| Descreva | Compare |
|---|---|
| ![Página inicial](docs/images/home.pt-BR.png) | ![Resultados por nota](docs/images/results.pt-BR.png) |

## Início rápido

Você precisa do [uv](https://docs.astral.sh/uv/getting-started/installation/) (ele mesmo instala o
Python) e de uma ou duas chaves de API gratuitas.

```bash
git clone https://github.com/filippoturazzi/JobScout.git && cd JobScout
uv sync
cp .env.example .env
uv run jobscout serve
```

Antes do último comando, preencha duas chaves no `.env`:

| Chave | Para quê | Onde |
|---|---|---|
| `LLM_API_KEY` | Ler o seu perfil e dar nota às vagas | Qualquer provedor compatível; o [Groq](https://console.groq.com/keys) tem plano gratuito |
| `GOOGLE_API_KEY` | Embeddings | [Google AI Studio](https://aistudio.google.com/apikey), gratuita |

Uma chave do Google em `LLM_API_KEY` serve para as duas coisas. Depois, abra <http://127.0.0.1:8000>.

> [!IMPORTANT]
> LinkedIn e Indeed não têm API pública, então o JobScout faz scraping deles com o
> [JobSpy](https://github.com/speedyapply/JobSpy), a partir do seu próprio IP e contra os termos de uso
> desses sites. Para deixá-los de fora, use `SOURCES=himalayas,remotive,github` no `.env`.
> [Mais sobre as fontes](docs/sources.md) (em inglês).

### Experimente sem chave

Um banco de demonstração com vagas inventadas:

```bash
uv run python scripts/seed_demo.py demo.db
DATABASE_URL=sqlite:///demo.db uv run jobscout serve              # bash
$env:DATABASE_URL = "sqlite:///demo.db"; uv run jobscout serve    # PowerShell
```

### Deixe rodando 24 horas

`docker compose up -d` sobe o app, o agendador e o Postgres. O guia de
[self-hosting](docs/self-hosting.md) (em inglês) explica como preparar o servidor e abrir a página pelo
celular.

## Como funciona

```mermaid
flowchart LR
    P["Seu parágrafo"] --> T["Termos de busca"] --> S["5 fontes de vagas"] --> D["Junta, filtra e guarda"]
    subgraph LangGraph["Grafo de matching, uma vaga por vez"]
        E[embed] --> F{"parecida o bastante?"}
        F -->|"sim"| L["LLM: nota e motivos"]
        F -->|"não"| X["Nota baixa, sem chamar o LLM"]
    end
    D --> E
```

Coletar, juntar vagas repetidas e filtrar é Python puro. O LangGraph cuida só do matching, e é a
condição no meio do grafo que impede as vagas fracas de chegarem ao LLM.

Feito com FastAPI, LangGraph, LangChain, SQLModel (SQLite ou Postgres), APScheduler e uma página em
HTML, CSS e JavaScript puros, sem etapa de build.

## Documentação

Em inglês: [fontes de vagas](docs/sources.md) · [matching, agendador e e-mail](docs/matching.md) ·
[self-hosting](docs/self-hosting.md) · [API HTTP](docs/api.md) ·
[atualizar um banco antigo](docs/upgrading.md) · [todas as configurações](.env.example)

Não há login. O JobScout só escuta em `127.0.0.1`; leia o guia de
[self-hosting](docs/self-hosting.md) antes de expor o app.

## Como contribuir

Um site de vagas novo é um arquivo e um teste. Veja o [CONTRIBUTING.md](CONTRIBUTING.md). Issues em
português são bem-vindas.

## Licença

[MIT](LICENSE)
