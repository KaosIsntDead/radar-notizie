# Radar notizie: guida all'installazione

Controlla ogni ora, dalle 8 di mattina alle 3 di notte, le notizie su Lockheed Martin, Salesforce, Boeing, Oklo, guerra, AI e nucleare. Quelle importanti arrivano su Telegram, tutte le altre sono nell'app.

Le password e le chiavi vanno inserite **solo** nella pagina dei secrets di GitHub (passo 4). Non scriverle nei file e non mandarle a nessuno.

## 1. Crea la chiave Finnhub
1. Registrati su https://finnhub.io (piano gratuito, solo per uso personale).
2. Nella dashboard copia la **API key**.

## 2. Crea il bot Telegram
1. Su Telegram cerca **@BotFather** (quello con la spunta blu), scrivi `/newbot` e segui le domande. Ti dà un **token**.
2. Apri la chat con il tuo nuovo bot e scrivigli "ciao". Senza questo passo il bot non può scriverti.

Il programma trova da solo la tua chat. Non dare a nessuno il nome del bot prima del primo avvio.

## 3. Carica il progetto su GitHub
1. Crea un account su https://github.com e poi un repository nuovo: nome `radar-notizie`, visibilità **Public**.
2. Nella pagina del repository vuoto scegli **uploading an existing file**.
3. Estrai lo zip, apri la cartella `radar-notizie` e trascina nella pagina **tutto il suo contenuto**, compresa la cartella `.github`. Su Mac le cartelle con il punto sono nascoste: mostrale con Cmd + Maiusc + punto.
4. Premi **Commit changes**.
5. Controlla che nell'elenco ci sia `.github`. Se manca: **Add file > Create new file**, scrivi come nome `.github/workflows/radar.yml` e incolla il contenuto di quel file.

Il repository è pubblico perché con un account gratuito GitHub pubblica pagine web solo da lì. Chiunque può vedere il codice e quali aziende segui, ma non le notizie raccolte (sono cifrate), né le tue chiavi.

## 4. Inserisci le chiavi
In **Settings > Secrets and variables > Actions** premi **New repository secret** e crea questi quattro:

| Nome | Valore |
|---|---|
| `APP_PASSWORD` | Una password nuova per aprire l'app, almeno 12 caratteri, mai usata altrove. Meglio 4 o 5 parole a caso |
| `FINNHUB_KEY` | La chiave del passo 1 |
| `TELEGRAM_TOKEN` | Il token del passo 2 |
| `SEC_EMAIL` | La tua email. La SEC chiede un contatto a chi usa i suoi dati in automatico |

## 5. Accendi
1. In **Settings > Pages**, alla voce **Source**, scegli **GitHub Actions**.
2. Apri la scheda **Actions**. Se GitHub lo chiede, conferma che vuoi attivare i workflow.
3. Scegli **Radar notizie** a sinistra e premi **Run workflow**.
4. Quando compare la spunta verde, ti arriva su Telegram il messaggio "Radar notizie è attivo" con il link all'app.

Da qui in poi parte da solo ogni ora.

## 6. Mettilo sul telefono
Apri il link nel messaggio di Telegram: l'app si apre già sbloccata. Non inoltrare quel link, perché chi lo ha può leggere le notizie. Poi:
Quando l'app te lo propone, premi **Attiva** per usare Face ID o l'impronta. Infine:
- **Android (Chrome):** menu con i tre puntini, **Aggiungi a schermata Home**.
- **iPhone (Safari):** pulsante Condividi, **Aggiungi alla schermata Home**. Serve iOS 16.4 o successivo.

## Se qualcosa non va

| Cosa vedi | Cosa fare |
|---|---|
| Cerchio rosso in Actions, errore su "Trova l'indirizzo dell'app" | Manca il passo 5.1 |
| "Manca APP_PASSWORD" | Ricontrolla nome e lunghezza del secret |
| L'app funziona ma Telegram tace | L'app mostra il motivo in alto. Di solito non hai ancora scritto al bot, o il token è sbagliato. Se al bot hanno scritto più persone, aggiungi il secret `TELEGRAM_CHAT_ID` con il tuo numero |
| "Fonti che non rispondono" | Se dura poche ore è normale: il programma recupera da solo |
| Un controllo salta o arriva in ritardo | GitHub non garantisce gli orari: il programma prova quattro volte all'ora e il controllo successivo recupera le notizie perse |

## Come cambiarlo
- **Aziende, temi, testate affidabili, soglie:** `monitor/config.py`.
- **Cosa è "importante":** `COMPANY_RULES` e `TOPIC_RULES` in `monitor/rules.py`.
- **Orario:** `FIRST_HOUR` e `LAST_HOUR` in `monitor/config.py`, più le ore UTC nella riga `cron` di `.github/workflows/radar.yml`.
- **Test:** `pip install -r requirements.txt pytest`, poi `python -m pytest`.

Caratteri: Barlow, licenza SIL Open Font (`site/fonts/LICENSE`).
