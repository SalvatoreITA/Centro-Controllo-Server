# 🖥️ Centro Controllo Server

[![hacs_badge](https://img.shields.io/badge/HACS-Custom-orange.svg)](https://github.com/hacs/integration)
[![version](https://img.shields.io/badge/version-v3.3.1-blue.svg)](https://github.com/SalvatoreITA/Centro-Controllo-Server/releases)
[![license](https://img.shields.io/badge/license-MIT-yellow.svg)](LICENSE)
[![maintainer](https://img.shields.io/badge/maintainer-Salvatore_Lentini_--_DomHouse.it-green.svg)](https://www.domhouse.it)

## 📖 Descrizione

Custom component per Home Assistant che tiene sotto controllo **Home Assistant e i tuoi server** (Proxmox, NAS, mini PC, Raspberry...): temperatura, CPU, RAM, disco, consumi, aggiornamenti, backup e riavvii programmati, con gli avvisi sul telefono quando qualcosa non va.

Si configura tutto dall'interfaccia, in **una sola integrazione**.

**Indice:** [Caratteristiche](#caratteristiche) · [Requisiti](#requisiti) · [Installazione](#installazione) · [Configurazione](#configurazione) · [Entità](#entita) · [Notifiche](#notifiche) · [Azioni ed evento](#azioni) · [Card](#card) · [Dal package YAML](#package) · [Problemi comuni](#problemi)

<a id="caratteristiche"></a>

## ✨ Caratteristiche

**Home Assistant**

- **Aggiornamenti** di Core, Supervisor, OS, add-on e Marketplace (HACS), con l'elenco e le versioni.
- **Report, backup e riavvio programmati**, ognuno con orario e giorni della settimana.
- **Tempo di avvio** e da quanto è attivo.
- **Login falliti**, con conteggio e avviso.
- **Conteggio** di entità e automazioni.

**Server** (quanti ne vuoi)

- **Temperatura, CPU, RAM e disco** con soglie regolabili e allarmi.
- **RAM e disco in GB**, usati, liberi e totali.
- **Energia e costi** di oggi, ieri, mese e anno, con i periodi precedenti.
- **Certificato SSL**: avviso prima della scadenza.
- **Ventola del rack** che si accende e si spegne in base alla temperatura.
- **Riavvio** a mano o programmato.

<a id="requisiti"></a>

## 📋 Requisiti

- Home Assistant **2024.12** o successivo.
- I sensori dei tuoi server già presenti in Home Assistant, ad esempio con **[System Monitor](https://www.home-assistant.io/integrations/systemmonitor/)** per la macchina di Home Assistant o **[Glances](https://www.home-assistant.io/integrations/glances/)** per le altre.
- *(Per aggiornamenti di Supervisor, OS e add-on e per riavviare la macchina di Home Assistant)*: Home Assistant **OS** o **Supervised**.
- *(Facoltativo)*: l'app Home Assistant sul telefono per le notifiche push.

> ℹ️ Il componente non misura nulla da solo: usa i sensori che gli indichi.

<a id="installazione"></a>

## 📦 Installazione

### Opzione A — HACS (consigliata)

1. In HACS apri il menu **⋮ → Repository personalizzati**.
2. Incolla `https://github.com/SalvatoreITA/Centro-Controllo-Server`, tipo **Integrazione**, poi **Aggiungi**.
3. Cerca **Centro Controllo Server**, installalo e **riavvia** Home Assistant.

### Opzione B — Manuale

1. Copia la cartella `custom_components/centro_controllo_server/` dentro `config/custom_components/`.
2. **Riavvia** Home Assistant.

<a id="configurazione"></a>

## ⚙️ Configurazione

Vai in **Impostazioni → Dispositivi e servizi → Aggiungi integrazione** e cerca **Centro Controllo Server**. Inserisci il **nome** e il **costo dell'energia** in €/kWh, poi aggiungi il primo server.

Per gli altri server usa **Configura → Aggiungi server**. Da lì puoi anche modificarli, rimuoverli e cambiare il costo dell'energia.

| Campo del server | Esempio | Note |
| ----- | ----- | ----- |
| **Nome** | `Proxmox` | Obbligatorio, diventa parte degli entity_id. |
| **Temperatura CPU** | `sensor.temperatura_cpu` | |
| **CPU / RAM / disco (%)** | `sensor.processor_use_percent` | |
| **RAM usata / libera** | `sensor.memory_use` / `sensor.memory_free` | Per vedere i GB. L'unità viene convertita da sola. |
| **Disco usato / libero** | `sensor.disk_use` / `sensor.disk_free` | Come sopra. |
| **Potenza** | `sensor.server_w` | In W o kW: energia e costi li calcola il componente. |
| **Ultimo avvio** | `sensor.last_boot` | Data e ora di accensione della macchina. |
| **Certificato SSL** | `sensor.certificato_ssl` | Data di scadenza o giorni rimanenti. |
| **Ventola rack** | `switch.ventola_rack` | Switch, ventola, luce o input_boolean. |
| **Temperatura rack** | `sensor.temperatura_rack` | Se vuoto usa la temperatura CPU. |
| **Riavvio** | `button.proxmox_reboot` | Pulsante, script o switch. |
| **È la macchina che ospita Home Assistant** | | Riavvia l'host senza indicare altro. |

Serve almeno un sensore tra temperatura, CPU, RAM, disco e potenza. Gli altri campi sono facoltativi: le entità dei campi vuoti non vengono create.

<a id="entita"></a>

## 📊 Entità principali

Esempio con integrazione `Centro Server` e server `Proxmox`:

| Entità | Cosa indica |
| ----- | ----- |
| `sensor.centro_server_aggiornamenti_disponibili` | Quanti aggiornamenti ci sono, con l'elenco negli attributi. |
| `sensor.centro_server_core` / `_supervisor` / `_os` | `Aggiornato` / `Non Aggiornato`, con le versioni. |
| `sensor.centro_server_tempo_di_avvio` | Secondi impiegati dall'ultimo avvio. |
| `sensor.centro_server_login_falliti` | Tentativi di accesso falliti. |
| `binary_sensor.proxmox_stato_server` | Acceso se c'è un allarme, con l'elenco negli attributi. |
| `sensor.proxmox_temperatura` / `_cpu` / `_ram` / `_disco` | Valori del server. |
| `sensor.proxmox_energia_oggi` / `_mese` / `_anno` | Consumi in kWh. |
| `sensor.proxmox_costo_oggi` / `_mese` / `_anno` | Costi in euro. |

**Soglie di base** (si cambiano dalle entità `number` o dalla card):

| Soglia | Valore |
| ----- | ----- |
| Temperatura | 75 °C, per almeno 2 minuti |
| CPU, RAM e disco | 90% |
| Ventola rack | accende sopra 55 °C, spegne sotto 45 °C |
| Certificato SSL | 7 giorni prima |

> ⚠️ Report, backup, riavvii programmati, notifiche aggiornamenti e ventola automatica sono **spenti di base**: accendi solo quelli che ti servono.

<a id="notifiche"></a>

## 🔔 Notifiche (blueprint)

[![Importa blueprint](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2FSalvatoreITA%2FCentro-Controllo-Server%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Fdomhouse%2Fcentro_controllo_server_notifiche.yaml)

Importa il blueprint e crea **una sola automazione**, che vale per Home Assistant e per tutti i server:

- **Dispositivi notifica push**: scegli dalla tendina i telefoni con l'app Home Assistant.
- **Altri servizi notifica push** *(facoltativo)*: per Telegram, gruppi notify e simili.
- **Notifiche da inviare**: scegli quali ricevere.

| Evento | Push |
| ----- | ----- |
| Avvio di Home Assistant | *✅ Home Assistant Avviato ✅ ⏱ Ripartito in 48,3 s* |
| CPU sopra soglia | *Stai utilizzando il 97 % di CPU disponibile* |
| Temperatura alta | *🌡 Temperatura elevata. Sono stati raggiunti 81 °C 🌡* |
| Certificato SSL | *🔐 Certificato SSL di Proxmox in scadenza tra 7 giorni 🔐* |
| Login errato | *Login Errato - 30/12/2026 - 21:14* |

> ℹ️ Una notifica arriva solo se è acceso il suo interruttore nell'integrazione **e** se è selezionata nel blueprint.

<a id="azioni"></a>

## 🧩 Azioni ed evento

```yaml
action: centro_controllo_server.invia_report
```

```yaml
action: centro_controllo_server.reset_energia
data:
  server: Proxmox   # facoltativo: senza, azzera tutti i server
```

Per le tue automazioni puoi ascoltare l'evento `centro_controllo_server_evento`, che contiene `sorgente`, `tipo`, `titolo` e `messaggio`.

<a id="card"></a>

## 🎨 Card Lovelace dedicata

Per vedere tutto in plancia c'è la **[DomHouse Server Card](https://github.com/SalvatoreITA/domhouse-server-card)**: trova da sola tutte le entità. Si installa da HACS come repository personalizzato di tipo **Dashboard**.

[![Anteprima della DomHouse Server Card](https://raw.githubusercontent.com/SalvatoreITA/domhouse-server-card/main/images/preview.png)](https://github.com/SalvatoreITA/domhouse-server-card)

<a id="package"></a>

## 🔁 Passaggio dal package YAML

Se usi il package **Statistiche Home Assistant** di DomHouse.it, rimuovi il file da `packages/`, riavvia, installa l'integrazione con gli stessi sensori e importa il blueprint. I contatori di energia e costi ripartono da zero.

<a id="problemi"></a>

## 🔧 Problemi comuni

- **Il tempo di avvio è vuoto**: compare dal primo riavvio dopo l'installazione.
- **"Attivo da" non compare**: indica il sensore dell'ultimo avvio. In System Monitor è disattivato, va abilitato.
- **Ultimo backup è vuoto**: mostra solo i backup fatti da Centro Controllo Server.
- **C'è un allarme per il certificato SSL**: controlla i giorni di preavviso nelle soglie.
- **Il push non arriva**: se hai rinominato il telefono in Home Assistant, scrivi il servizio a mano in *Altri servizi notifica push*.

## ☕ Supporta il Progetto

Ogni piccolo supporto fa un'enorme differenza: mi aiuta a mantenere vivo l'entusiasmo e mi stimola a creare e condividere nuove soluzioni per la community. Grazie di cuore per il tuo aiuto! 🚀

[![ko-fi](https://ko-fi.com/img/githubbutton_sm.svg)](https://ko-fi.com/salvatore_dh)

## 📄 Licenza

Distribuito con licenza [MIT](LICENSE).

## ❤️ Crediti
Sviluppato da [Salvatore Lentini - DomHouse.it](https://www.domhouse.it)
