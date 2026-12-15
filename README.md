# Aule del Dipartimento

Consultazione dell'occupazione delle aule su mappe SVG. I dati arrivano da EasyAcademy (UniTN).

- **frontend/**: Vue 3 + Vite + Bootstrap 6 (alpha), font Roboto da Google Fonts
- **backend/**: FastAPI + SQLAlchemy 2 + Alembic. Usa SQLite per ora; qualsiasi `DATABASE_URL` supportato da SQLAlchemy funziona.
- **examples/**: SVG di esempio

## Requisiti

- Python ≥ 3.11
- Node ≥ 20.19

## Backend

```bash
cd backend
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env        # poi compila le variabili
.venv/bin/uvicorn app.main:app --reload --port 8000
```

All'avvio il backend esegue tre operazioni:
1. applica le migrazioni Alembic, quindi non serve lanciare `alembic upgrade head` a mano;
2. avvia la sincronizzazione con EasyAcademy;
3. se esiste `frontend/dist`, serve anche la build del frontend con fallback SPA. In questo caso basta un solo processo.

Test: `.venv/bin/python -m pytest`

### Variabili d'ambiente

Le variabili si possono mettere in `backend/.env` o nell'ambiente.

| Variabile | Default | Descrizione |
|---|---|---|
| `GOOGLE_CLIENT_ID` / `GOOGLE_CLIENT_SECRET` | — | Client OAuth di Google |
| `SECRET_KEY` | `change-me` | Firma del cookie di sessione. **Va cambiata.** |
| `ADMIN_EMAIL` | — | Unico account ammesso in `/admin` |
| `DATABASE_URL` | `sqlite:///backend/aule.db` | URL SQLAlchemy |
| `FRONTEND_URL` | `http://localhost:5173` | URL pubblico del sito. Se inizia con `https`, il cookie è `Secure`. |
| `BACKEND_URL` | = `FRONTEND_URL` | URL pubblico da cui il browser raggiunge `/api` |
| `NUM_DAYS` | `90` | Giorni sincronizzati, oggi compreso |
| `QUERY_INTERVAL` | `10` | Minuti tra una richiesta e la successiva |
| `TODAY_EVERY_N_TICKS` | `2` | Ogni N richieste si riaggiorna oggi (`0` = oggi solo nella rotazione) |
| `SYNC_ENABLED` | `true` | Disattiva la sincronizzazione (utile in sviluppo) |
| `LOCK_FILE` | `backend/sync.lock` | Lock per avere un solo processo che sincronizza |
| `FRONTEND_DIST` | `frontend/dist` | Build del frontend servita da FastAPI |

### Login con Google

1. Su [Google Cloud Console](https://console.cloud.google.com/apis/credentials) crea un *ID client OAuth* di tipo **Applicazione web**.
2. Aggiungi come *URI di reindirizzamento autorizzato* `{BACKEND_URL o FRONTEND_URL}/api/auth/callback`. In sviluppo è `http://localhost:5173/api/auth/callback`.
3. Copia ID e secret in `.env`.

Frontend e backend devono stare sullo **stesso dominio**: il cookie di sessione è `SameSite=Lax` e non c'è CORS. In sviluppo questo lo garantisce il proxy di Vite. Le chiamate admin che modificano dati richiedono l'header `X-Requested-With: fetch` come protezione CSRF; il frontend lo invia sempre.

### Sincronizzazione

I parametri della chiamata stanno in cima a [backend/app/sync.py](backend/app/sync.py):
- `EASYACADEMY_URL`;
- `EASYACADEMY_BODY`, con il segnaposto `DATE`;
- `DATE_FORMAT`;
- `USER_AGENT`: il server risponde 403 allo User-Agent di default di httpx.

Il ciclo funziona così:
- **Rotazione.** Ogni `QUERY_INTERVAL` minuti viene interrogato un giorno: da domani fino a oggi + `NUM_DAYS` − 1, poi si ricomincia.
- **Giorno corrente.** Ogni `TODAY_EVERY_N_TICKS` tick si interroga oggi al posto del giorno successivo della rotazione. Con `0`, oggi rientra nella rotazione normale.
- **Ripresa.** La posizione della rotazione è salvata nel DB, quindi un riavvio riprende da dove era rimasto.
- **Errori.** Se una richiesta fallisce, al tick successivo si riprova lo stesso giorno.
- **Aggiornamento dei dati.** Gli eventi di un giorno vengono sostituiti in blocco, così spariscono anche quelli cancellati alla fonte. Gli eventi annullati (`Annullato = 1`) vengono ignorati.
- **Storico.** I giorni passati restano nel DB e non vengono più aggiornati.
- **Colori.** L'API non assegna un colore al singolo evento: il sito originale colora per *tipo* (Lezione, Esame, …), usando la palette `colori` nell'ordine di apparizione del giorno. Qui l'associazione tipo → colore viene salvata alla prima occorrenza, così un tipo mantiene sempre lo stesso colore.
- **Più worker.** Con più worker uvicorn solo il processo che ottiene il lock su `LOCK_FILE` (`flock`, quindi Linux/macOS) sincronizza. Gli altri riprovano ogni minuto e subentrano se il primo termina.

Lo stato della sincronizzazione è visibile in fondo alla pagina admin.

## Frontend

```bash
cd frontend
npm install
npm run dev      # http://localhost:5173, /api inoltrato a http://127.0.0.1:8000
npm run build    # genera frontend/dist, servita poi dal backend
```

Variabili facoltative (`frontend/.env`):
- `VITE_SITE_TITLE`: titolo in alto a sinistra;
- `BACKEND_DEV_URL`: solo per `npm run dev`, è il target del proxy.

## Display all'ingresso

`/display` è una pagina pensata per un monitor 16:9, solo in tema chiaro e senza intestazioni.
- Al centro ci sono le miniature delle prime 4 mappe in una griglia 2×2, nell'ordine dell'admin.
- Ai lati ci sono le aule occupate di ciascun piano, ognuna con evento, docenti e orario: a sinistra le mappe 1 e 3, a destra le 2 e 4.
- Sotto le aule occupate, evidenziate in giallo, ci sono le prenotazioni che iniziano entro un'ora (`UPCOMING_MINUTES` in `DisplayView.vue`).
- Nelle miniature, un'aula libera che verrà occupata entro l'ora ha le righine gialle.
- Per le aule con nomi lunghi, che nelle miniature non si leggono, nell'admin si può impostare un **nome display**: un nome breve facoltativo, usato solo nelle miniature. Le tabelle mostrano sempre il nome completo.
- La pagina segue l'ora attuale: l'orologio avanza ogni 15 secondi e a mezzanotte si passa al giorno dopo.
- Le prenotazioni si ricaricano ogni 60 secondi (`REFRESH_SECONDS`, oppure `?refresh=SECONDI`, minimo 10) e le mappe ogni ora.
- Una richiesta parte solo quando la precedente è finita. Se fallisce, o non risponde entro 20 secondi, si tengono i dati che ci sono e si riprova al giro dopo. Dopo 3 fallimenti di fila compare in basso un avviso discreto ("Dati non aggiornati dalle …"), che sparisce alla prima risposta buona.
- Se una tabella non ci sta, il testo si riduce automaticamente.
- Per simulare un momento preciso: `/display?datetime=2026-12-02T11:00`. Al posto di `T` va bene anche uno spazio o `_`; in alternativa si possono usare `?date=2026-12-02&time=11:00`. In simulazione l'ora resta ferma.

## Mappe SVG

Un SVG per piano, esportato da Illustrator. I livelli sono i `<g id="…">` figli diretti di `<svg>`:

- **`sfondo`**: contorno dell'edificio. Viene mostrato senza riempimento, con bordo di 5px nero (tema chiaro) o bianco (tema scuro).
- **`scritte`**: etichette (scale, ingresso, …). Restano invariate; cambia solo il colore del testo per seguire il tema.
- **tutti gli altri livelli** sono aule. Dall'admin ciascuno si associa con un menu a discesa a un'aula dell'API (`room_name (room_code)`), più un'etichetta facoltativa da mostrare sulla mappa.

Altri dettagli:
- Il centro dell'etichetta si calcola sulle sole forme del livello: un testo finito per errore dentro un livello-aula non sposta l'etichetta.
- Un livello non associato appare sempre libero.
- Un'aula dell'API non associata viene ignorata.
- Più livelli, anche su mappe diverse, possono puntare alla stessa aula; nell'admin viene segnalato.

All'upload l'SVG viene sanificato: rimossi script, attributi `on*`, link esterni e metadati di Illustrator. Le classi CSS ricevono un prefisso univoco, perché lo `<style>` di un SVG inline vale per tutta la pagina. Sostituendo l'SVG di una mappa, le associazioni dei livelli ancora presenti vengono mantenute. Eliminando una mappa, si eliminano anche le sue associazioni.

## API

| Metodo | Percorso | Descrizione |
|---|---|---|
| GET | `/api/maps` | Mappe in ordine, con livelli e aule associate |
| GET | `/api/maps/{id}/svg` | SVG sanificato |
| GET | `/api/events?date=YYYY-MM-DD` | Eventi del giorno sulle aule associate. È l'unica chiamata che cambia con la data. |
| GET/POST | `/api/auth/login`, `/callback`, `/me`, `/logout` | Login Google |
| * | `/api/admin/…` | Mappe (CRUD, ordine, associazioni), aule, stato della sincronizzazione |

## Produzione

Una configurazione minima:

```bash
cd frontend && npm ci && npm run build
cd ../backend && .venv/bin/uvicorn app.main:app --host 0.0.0.0 --port 8000 --proxy-headers
```

Davanti va un reverse proxy HTTPS (nginx, Caddy, …) che inoltra tutto a uvicorn. In alternativa nginx serve `frontend/dist` e inoltra solo `/api` a uvicorn: anche così resta tutto sullo stesso dominio.

### Docker

```bash
cp .env.example .env   # DB_PATH, PORT, UID/GID, VITE_SITE_TITLE
docker compose up -d --build
```

La configurazione dell'app viene letta da `backend/.env`; `DATABASE_URL` e `LOCK_FILE` sono forzati sulla cartella `DB_PATH` montata in `/data`.
