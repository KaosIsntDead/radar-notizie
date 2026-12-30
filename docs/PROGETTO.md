# Radar notizie: progetto

**Scopo.** Seguire dal telefono le notizie che possono riguardare Lockheed Martin (LMT), Salesforce (CRM), Boeing (BA) e Oklo (OKLO), più guerra, AI e nucleare.

**Decisioni di Ivan**
- Controllo ogni ora, solo dalle 8 di mattina alle 3 di notte (ora italiana). Il controllo delle 8 recupera la notte.
- Versione autonoma su GitHub, non dentro Claude.
- Notifiche su Telegram solo per le notizie importanti.

**Scelte tecniche**
- Python senza server: parte da GitHub Actions al minuto 7 (al minuto 0 GitHub è più intasato).
- Fonti: Finnhub, GDELT, SEC EDGAR, NRC, contratti del Pentagono. Google News fa da riserva se GDELT o il Pentagono non rispondono.
- Una fonte che cade non ferma le altre; lo stato di ognuna si vede nell'app.
- L'archivio è cifrato (AES-256-GCM, chiave da password): il repository è pubblico, le notizie raccolte no. Serve anche perché Finnhub gratis è solo per uso personale.
- Archivio sul ramo `data`, riscritto ogni volta, così il repository non cresce.
- I registri di GitHub sono pubblici: contengono solo conteggi, mai titoli o chiavi.

**Approcci scartati**
- Dentro Claude: consuma il piano a ogni ricerca.
- Server proprio: costo e manutenzione inutili per un controllo all'ora.

**Fuori dal progetto, per ora:** traduzione e riassunti con AI, prezzi in borsa, consigli di investimento.
