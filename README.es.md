# JobScout

[English](README.md) · [Português](README.pt-BR.md) · **Español**

[![CI](https://github.com/filippoturazzi/JobScout/actions/workflows/ci.yml/badge.svg)](https://github.com/filippoturazzi/JobScout/actions/workflows/ci.yml)
[![Docker](https://github.com/filippoturazzi/JobScout/actions/workflows/docker.yml/badge.svg)](https://github.com/filippoturazzi/JobScout/actions/workflows/docker.yml)
![Python 3.12](https://img.shields.io/badge/python-3.12-3776AB)
[![MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)

Describe en un párrafo el empleo que buscas. JobScout lo busca en varios portales, puntúa cada oferta
según tu perfil con un LLM y te explica **por qué** encaja o no contigo. Funciona en tu ordenador, con
tu propia clave.

![Puntuación de una oferta con su explicación y las habilidades que coinciden y faltan](docs/images/detail.png)

## Qué hace

- **Lee un párrafo y pregunta el resto.** El nivel, la modalidad, el lugar y las habilidades salen de tu
  texto; unas preguntas cortas resuelven lo que falte.
- **O empieza por tu currículum.** Adjunta un archivo PDF, Word, ODT, RTF o de texto y elige el empleo
  que buscas. Los datos de contacto se eliminan en tu ordenador antes de que la IA lo lea, y el archivo no
  se guarda.
- **Busca en cinco fuentes**: Himalayas, Remotive, LinkedIn, Indeed y repositorios brasileños de empleo
  en GitHub.
- **Explica cada puntuación**: de 0 a 100, con el motivo, las habilidades que coinciden, las que faltan y
  las señales de alerta.
- **Gasta poco en IA.** Los embeddings descartan las ofertas débiles antes de llamar al LLM, y cada
  búsqueda tiene un límite fijo.
- **Funciona con el modelo que tengas**: Groq, DeepSeek, Google, OpenAI, Anthropic u Ollama en local.
- **Lleva el control**: guarda, marca como solicitada, descarta, refina la búsqueda y expórtala a Excel.
- **Interfaz en inglés y portugués**, con tema claro y oscuro.

| Describe | Compara |
|---|---|
| ![Página de inicio](docs/images/home.png) | ![Resultados ordenados](docs/images/results.png) |

## Inicio rápido

Necesitas [uv](https://docs.astral.sh/uv/getting-started/installation/) (instala Python por ti) y una o
dos claves de API gratuitas.

```bash
git clone https://github.com/filippoturazzi/JobScout.git && cd JobScout
uv sync
cp .env.example .env
uv run jobscout serve
```

Antes del último comando, rellena dos claves en `.env`:

| Clave | Para qué | Dónde |
|---|---|---|
| `LLM_API_KEY` | Leer tu perfil y puntuar las ofertas | Cualquier proveedor compatible; [Groq](https://console.groq.com/keys) tiene plan gratuito |
| `GOOGLE_API_KEY` | Embeddings | [Google AI Studio](https://aistudio.google.com/apikey), gratis |

Una clave de Google en `LLM_API_KEY` sirve para ambas cosas. Después abre <http://127.0.0.1:8000>.

> [!IMPORTANT]
> LinkedIn e Indeed no tienen API pública, así que JobScout les hace scraping con
> [JobSpy](https://github.com/speedyapply/JobSpy), desde tu propia IP y en contra de sus términos de
> uso. Para excluirlos, pon `SOURCES=himalayas,remotive,github` en `.env`.
> [Más sobre las fuentes](docs/sources.md) (en inglés).

### Pruébalo sin clave

Una base de datos de demostración con ofertas inventadas:

```bash
uv run python scripts/seed_demo.py demo.db
DATABASE_URL=sqlite:///demo.db uv run jobscout serve              # bash
$env:DATABASE_URL = "sqlite:///demo.db"; uv run jobscout serve    # PowerShell
```

### Déjalo funcionando 24 horas

`docker compose up -d` arranca la aplicación, el planificador y Postgres. La guía de
[self-hosting](docs/self-hosting.md) (en inglés) explica cómo preparar el servidor y abrir la página
desde el móvil.

## Cómo funciona

```mermaid
flowchart LR
    P["Tu párrafo"] --> T["Términos de búsqueda"] --> S["5 fuentes de empleo"] --> D["Une, filtra y guarda"]
    subgraph LangGraph["Grafo de matching, una oferta cada vez"]
        E[embed] --> F{"¿se parece lo suficiente?"}
        F -->|"sí"| L["LLM: puntuación y motivos"]
        F -->|"no"| X["Puntuación baja, sin llamar al LLM"]
    end
    D --> E
```

Recopilar, unir duplicados y filtrar es Python puro. LangGraph solo ejecuta el matching, y la condición
del grafo es lo que evita que las ofertas débiles lleguen al LLM.

Hecho con FastAPI, LangGraph, LangChain, SQLModel (SQLite o Postgres), APScheduler y una página en HTML,
CSS y JavaScript puros, sin compilación.

## Documentación

En inglés: [fuentes de empleo](docs/sources.md) · [matching, planificador y correo](docs/matching.md) ·
[self-hosting](docs/self-hosting.md) · [API HTTP](docs/api.md) ·
[actualizar una base de datos antigua](docs/upgrading.md) · [todos los ajustes](.env.example)

No hay inicio de sesión. JobScout solo escucha en `127.0.0.1`; lee la guía de
[self-hosting](docs/self-hosting.md) antes de exponerlo.

## Contribuir

Un portal nuevo es un archivo y un test. Consulta [CONTRIBUTING.md](CONTRIBUTING.md).

## Licencia

[MIT](LICENSE)
