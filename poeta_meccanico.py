import pandas as pd
import streamlit as st
from datetime import date, datetime
import requests
import base64
import io

# ---------------------------------------------------------
# HELPER PER RECUPERO SICURO DI ST.SECRETS
# ---------------------------------------------------------
def safe_get_secret(key: str, default: str = "") -> str:
    try:
        return st.secrets.get(key, default)
    except Exception:
        return default

# ---------------------------------------------------------
# AUTENTICAZIONE E PROTEZIONE CON PASSWORD
# ---------------------------------------------------------
if "authenticated" not in st.session_state:
    st.session_state.authenticated = False

if not st.session_state.authenticated:
    st.title("🔒 Accesso Officina Bus")
    password_input = st.text_input("Inserisci la password di accesso:", type="password")
    
    # Recupera password da st.secrets con fallback sicuro
    target_password = safe_get_secret("APP_PASSWORD", "officina123")
    
    if st.button("Accedi"):
        if password_input == target_password:
            st.session_state.authenticated = True
            st.rerun()
        else:
            st.error("Password errata. Riprova.")
    st.stop()

# ---------------------------------------------------------
# CONFIGURAZIONE GITHUB STORAGE (CSV)
# ---------------------------------------------------------
GITHUB_REPO = safe_get_secret("GITHUB_REPO", "")
GITHUB_TOKEN = safe_get_secret("GITHUB_TOKEN", "")
FILE_PATH = "officina_bus.csv"

DEFAULT_COLUMNS = [
    "id", "numero_vettura", "date_esecuzione", "lavoro_eseguito", 
    "con_chi", "assegnato_da", "stato", "note_stato", "created_at"
]

def get_github_headers() -> dict:
    return {
        "Authorization": f"Bearer {GITHUB_TOKEN}",
        "Accept": "application/vnd.github.v3+json"
    }

def load_all_interventi() -> pd.DataFrame:
    if not GITHUB_REPO or not GITHUB_TOKEN:
        st.error("Configurazione GitHub mancante! Verificare GITHUB_REPO e GITHUB_TOKEN in st.secrets.")
        return pd.DataFrame(columns=DEFAULT_COLUMNS)
    
    url = f"https://api.github.com/repos/{GITHUB_REPO}/contents/{FILE_PATH}"
    try:
        response = requests.get(url, headers=get_github_headers(), timeout=10)
        if response.status_code == 200:
            data = response.json()
            content_decoded = base64.b64decode(data["content"]).decode("utf-8")
            if not content_decoded.strip():
                return pd.DataFrame(columns=DEFAULT_COLUMNS)
            
            df = pd.read_csv(io.StringIO(content_decoded))
            for col in DEFAULT_COLUMNS:
                if col not in df.columns:
                    df[col] = ""
            
            # Ordinamento decrescente per ID
            if "id" in df.columns and not df.empty:
                df["id"] = pd.to_numeric(df["id"], errors="coerce").fillna(0).astype(int)
                df = df.sort_values(by="id", ascending=False).reset_index(drop=True)
            return df
        elif response.status_code == 404:
            # Se il file non esiste ancora sul repository
            return pd.DataFrame(columns=DEFAULT_COLUMNS)
        else:
            st.error(f"Errore lettura da GitHub ({response.status_code}): {response.text}")
            return pd.DataFrame(columns=DEFAULT_COLUMNS)
    except Exception as e:
        st.error(f"Errore durante il caricamento dei dati da GitHub: {e}")
        return pd.DataFrame(columns=DEFAULT_COLUMNS)

def save_all_interventi(df: pd.DataFrame) -> bool:
    if not GITHUB_REPO or not GITHUB_TOKEN:
        st.error("Configurazione GitHub mancante! Impossibile salvare.")
        return False

    url = f"https://api.github.com/repos/{GITHUB_REPO}/contents/{FILE_PATH}"
    
    # Recupero eventuale SHA per l'aggiornamento
    sha = None
    try:
        resp_get = requests.get(url, headers=get_github_headers(), timeout=10)
        if resp_get.status_code == 200:
            sha = resp_get.json().get("sha")
    except Exception:
        pass

    csv_buffer = io.StringIO()
    df.to_csv(csv_buffer, index=False)
    content_bytes = csv_buffer.getvalue().encode("utf-8")
    content_b64 = base64.b64encode(content_bytes).decode("utf-8")

    payload = {
        "message": "Aggiornamento registro interventi officina_bus.csv via App Streamlit",
        "content": content_b64
    }
    if sha:
        payload["sha"] = sha

    try:
        resp_put = requests.put(url, headers=get_github_headers(), json=payload, timeout=10)
        if resp_put.status_code in [200, 201]:
            return True
        else:
            st.error(f"Errore salvataggio su GitHub ({resp_put.status_code}): {resp_put.text}")
            return False
    except Exception as e:
        st.error(f"Errore di connessione GitHub durante il salvataggio: {e}")
        return False

def get_unique_values(column_name: str) -> list:
    df = load_all_interventi()
    if not df.empty and column_name in df.columns:
        vals = df[column_name].dropna().astype(str).str.strip()
        vals = vals[vals != ""].unique().tolist()
        return vals
    return []

# ---------------------------------------------------------
# INTERFACCIA PRINCIPALE STREAMLIT
# ---------------------------------------------------------
st.title("🚌 Gestione Officina Autobus & Manutenzione")

tab1, tab2, tab3 = st.tabs(["🔧 NUOVO INTERVENTO", "📋 REGISTRO & RICERCA", "📊 RIEPILOGO OFFICINA"])

# ---------------------------------------------------------
# TAB 1: NUOVO INTERVENTO
# ---------------------------------------------------------
with tab1:
    st.header("Inserimento Nuovo Intervento")
    
    if "nuove_date" not in st.session_state:
        st.session_state.nuove_date = []

    # Recupera suggerimenti per l'autocompletamento
    esecutori_frequenti = get_unique_values("con_chi")
    assegnatori_frequenti = get_unique_values("assegnato_da")

    col1, col2 = st.columns(2)
    
    with col1:
        vettura = st.text_input("Numero Vettura / Matricola Bus *", placeholder="es. 412 o 1085")
        
        st.subheader("Date di Esecuzione")
        c_date1, c_date2 = st.columns([2, 1])
        with c_date1:
            data_selezionata = st.date_input("Seleziona data", value=date.today())
        with c_date2:
            st.write("")
            st.write("")
            if st.button("+ Aggiungi Data"):
                data_str = data_selezionata.strftime("%d/%m/%Y")
                if data_str not in st.session_state.nuove_date:
                    st.session_state.nuove_date.append(data_str)
                    st.success(f"Aggiunta: {data_str}")
        
        if st.session_state.nuove_date:
            st.write("**Date selezionate per l'intervento:**")
            st.info(", ".join(st.session_state.nuove_date))
            if st.button("Pulisci elenco date"):
                st.session_state.nuove_date = []
                st.rerun()
        else:
            st.caption("Aggiungi almeno una data tramite il pulsante sopra.")

    with col2:
        stato = st.selectbox("Stato Intervento *", ["Completato", "In corso", "In attesa ricambi"])
        
        note_stato = ""
        if stato in ["In corso", "In attesa ricambi"]:
            note_stato = st.text_area(
                "Note su lavorazione in corso / ricambi attesi *", 
                height=100, 
                placeholder="es. Codice ricambio #12345 in ordine da Fornitore X, atteso per lunedì..."
            )
        
        if esecutori_frequenti:
            st.caption(f"Meccanici usati in precedenza: {', '.join(esecutori_frequenti[:5])}")
        esecutori = st.text_input("Chi ha eseguito il lavoro / Con chi *", placeholder="es. Mario Rossi, Giuseppe Verdi")
        
        if assegnatori_frequenti:
            st.caption(f"Responsabili usati in precedenza: {', '.join(assegnatori_frequenti[:5])}")
        assegnato_da = st.text_input("Chi ha assegnato il compito *", placeholder="es. Capofficina Bianchi")

    descrizione = st.text_area("Lavoro Eseguito / Descrizione Intervento *", height=120, placeholder="Descrivere dettagliatamente le operazioni svolte (es. Sostituzione pastiglie freni, riparazione impianto elettrico...)")

    if st.button("💾 Salva Intervento", use_container_width=True):
        if not vettura.strip():
            st.error("Il campo 'Numero Vettura' è obbligatorio.")
        elif not st.session_state.nuove_date:
            st.error("Inserisci almeno una data di esecuzione.")
        elif not descrizione.strip():
            st.error("La descrizione del lavoro è obbligatoria.")
        elif not esecutori.strip():
            st.error("Inserire chi ha eseguito il lavoro.")
        elif not assegnato_da.strip():
            st.error("Inserire chi ha assegnato il compito.")
        else:
            df_all = load_all_interventi()
            
            # Calcolo ID incremento
            if not df_all.empty and "id" in df_all.columns:
                max_id = pd.to_numeric(df_all["id"], errors="coerce").fillna(0).max()
                new_id = int(max_id) + 1
            else:
                new_id = 1
                
            stringa_date = ", ".join(st.session_state.nuove_date)
            new_row = {
                "id": new_id,
                "numero_vettura": vettura.strip(),
                "date_esecuzione": stringa_date,
                "lavoro_eseguito": descrizione.strip(),
                "con_chi": esecutori.strip(),
                "assegnato_da": assegnato_da.strip(),
                "stato": stato,
                "note_stato": note_stato.strip(),
                "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            }
            
            df_updated = pd.concat([pd.DataFrame([new_row]), df_all], ignore_index=True)
            if save_all_interventi(df_updated):
                st.session_state.nuove_date = []
                st.success("✅ Intervento salvato con successo su GitHub!")
                st.rerun()

# ---------------------------------------------------------
# TAB 2: REGISTRO & RICERCA
# ---------------------------------------------------------
with tab2:
    st.header("Registro Interventi e Ricerca")
    
    df_all = load_all_interventi()
    
    if df_all.empty:
        st.info("Nessun intervento registrato nel database.")
    else:
        st.subheader("🔍 Filtri di Ricerca")
        f_col1, f_col2, f_col3, f_col4 = st.columns(4)
        
        list_vetture = ["TUTTE"] + sorted([str(x) for x in df_all["numero_vettura"].dropna().unique()])
        list_stati = ["Tutti", "Completato", "In corso", "In attesa ricambi"]
        
        with f_col1:
            filt_vettura = st.selectbox("Filtra per Vettura", list_vetture)
        with f_col2:
            filt_stato = st.selectbox("Filtra per Stato", list_stati)
        with f_col3:
            search_meccanico = st.text_input("Ricerca Meccanico", placeholder="Nome meccanico...")
        with f_col4:
            search_testo = st.text_input("Ricerca nel testo lavoro / note", placeholder="Parola chiave...")

        # Applicazione filtri
        df_filtered = df_all.copy()
        
        if filt_vettura != "TUTTE":
            df_filtered = df_filtered[df_filtered["numero_vettura"].astype(str) == filt_vettura]
        if filt_stato != "Tutti":
            df_filtered = df_filtered[df_filtered["stato"] == filt_stato]
        if search_meccanico.strip():
            df_filtered = df_filtered[df_filtered["con_chi"].fillna("").str.contains(search_meccanico, case=False, na=False)]
        if search_testo.strip():
            mask_desc = df_filtered["lavoro_eseguito"].fillna("").str.contains(search_testo, case=False, na=False)
            mask_note = df_filtered["note_stato"].fillna("").str.contains(search_testo, case=False, na=False)
            df_filtered = df_filtered[mask_desc | mask_note]

        st.subheader(f"Risultati ({len(df_filtered)} interventi trovati)")
        
        # Display Tabella
        cols_to_show = [c for c in DEFAULT_COLUMNS if c in df_filtered.columns]
        
        st.dataframe(
            df_filtered[cols_to_show],
            use_container_width=True,
            column_config={
                "id": "ID",
                "numero_vettura": "Vettura",
                "date_esecuzione": "Date Esecuzione",
                "lavoro_eseguito": "Lavoro Eseguito",
                "con_chi": "Esecutore/i",
                "assegnato_da": "Assegnato da",
                "stato": "Stato",
                "note_stato": "Note Operative / Ricambi",
                "created_at": "Data Inserimento"
            }
        )

        # Export CSV
        csv_data = df_filtered.to_csv(index=False).encode('utf-8')
        st.download_button(
            label="📥 Esporta Registro Filtrato in CSV",
            data=csv_data,
            file_name="registro_officina_bus.csv",
            mime="text/csv"
        )

        st.divider()

        # Gestione Modifiche ed Eliminazioni
        st.subheader("✏️ Modifica o Elimina Intervento")
        
        if not df_filtered.empty:
            id_selezionato = st.selectbox("Seleziona ID intervento da modificare/eliminare", df_filtered["id"].tolist())
            
            row_selected = df_filtered[df_filtered["id"] == id_selezionato].iloc[0]
            
            m_col1, m_col2, m_col3 = st.columns(3)
            
            stati_modifica = ["Completato", "In corso", "In attesa ricambi"]
            stato_attuale = str(row_selected["stato"])
            idx_stato_attuale = stati_modifica.index(stato_attuale) if stato_attuale in stati_modifica else 0
            
            with m_col1:
                nuovo_stato = st.selectbox("Aggiorna Stato", stati_modifica, index=idx_stato_attuale)
                
                note_attuali = str(row_selected["note_stato"]) if pd.notna(row_selected["note_stato"]) else ""
                nuove_note = st.text_area(
                    "Note Operative / Ricambi attesi", 
                    value=note_attuali, 
                    height=100, 
                    placeholder="Aggiorna qui lo stato dei ricambi o del lavoro..."
                )
                
                if st.button("Aggiorna Stato & Note"):
                    idx_match = df_all.index[df_all["id"] == id_selezionato].tolist()
                    if idx_match:
                        df_all.loc[idx_match[0], "stato"] = nuovo_stato
                        df_all.loc[idx_match[0], "note_stato"] = nuove_note.strip()
                        if save_all_interventi(df_all):
                            st.success("Stato e note aggiornati!")
                            st.rerun()

            with m_col2:
                nuova_data_agg = st.date_input("Aggiungi Data di lavorazione", value=date.today(), key="add_date_edit")
                if st.button("Aggiungi Data all'Intervento"):
                    date_attuali_str = str(row_selected["date_esecuzione"]) if pd.notna(row_selected["date_esecuzione"]) else ""
                    date_attuali = [d.strip() for d in date_attuali_str.split(",") if d.strip()]
                    nuova_d_str = nuova_data_agg.strftime("%d/%m/%Y")
                    if nuova_d_str not in date_attuali:
                        date_attuali.append(nuova_d_str)
                        nuova_stringa_date = ", ".join(date_attuali)
                        
                        idx_match = df_all.index[df_all["id"] == id_selezionato].tolist()
                        if idx_match:
                            df_all.loc[idx_match[0], "date_esecuzione"] = nuova_stringa_date
                            if save_all_interventi(df_all):
                                st.success("Data aggiunta con successo!")
                                st.rerun()
                    else:
                        st.warning("Data già presente.")

            with m_col3:
                st.write("")
                st.write("")
                if st.button("🗑️ ELIMINA INTERVENTO", type="primary"):
                    df_all = df_all[df_all["id"] != id_selezionato]
                    if save_all_interventi(df_all):
                        st.warning("Intervento eliminato!")
                        st.rerun()

# ---------------------------------------------------------
# TAB 3: RIEPILOGO OFFICINA
# ---------------------------------------------------------
with tab3:
    st.header("Riepilogo & Statistiche Officina")
    
    df_all = load_all_interventi()
    
    if df_all.empty:
        st.info("Nessun dato disponibile per il riepilogo.")
    else:
        totale_interventi = len(df_all)
        lavori_in_corso = len(df_all[df_all["stato"].isin(["In corso", "In attesa ricambi"])])
        
        vettura_counts = df_all["numero_vettura"].value_counts()
        vettura_top = vettura_counts.idxmax() if not vettura_counts.empty else "N/A"
        vettura_top_count = vettura_counts.max() if not vettura_counts.empty else 0
        
        kpi1, kpi2, kpi3 = st.columns(3)
        kpi1.metric("Totale Interventi Registrati", totale_interventi)
        kpi2.metric("Lavori Non Completati", lavori_in_corso)
        kpi3.metric("Vettura con più interventi", f"Bus {vettura_top}", f"{vettura_top_count} interventi")
        
        st.divider()
        
        st.subheader("🔍 Storico Completo Singola Vettura")
        vetture_disponibili = sorted([str(v) for v in df_all["numero_vettura"].dropna().unique()])
        
        if vetture_disponibili:
            vettura_scelta = st.selectbox("Seleziona il Numero Vettura", vetture_disponibili)
            df_vettura = df_all[df_all["numero_vettura"].astype(str) == vettura_scelta]
            
            st.write(f"**Storico interventi per il Bus Vettura {vettura_scelta}:** ({len(df_vettura)} interventi totali)")
            
            for idx, row in df_vettura.iterrows():
                with st.expander(f"Intervento del {row.get('date_esecuzione', 'N/D')} - Stato: {row.get('stato', 'N/D')}"):
                    st.write(f"**Descrizione Lavoro:** {row.get('lavoro_eseguito', '')}")
                    if pd.notna(row.get('note_stato')) and str(row.get('note_stato')).strip():
                        st.warning(f"📌 **Note Operative / Ricambi:** {row.get('note_stato')}")
                    st.write(f"**Eseguito da:** {row.get('con_chi', '')}")
                    st.write(f"**Assegnato da:** {row.get('assegnato_da', '')}")
                    if "created_at" in row and pd.notna(row["created_at"]):
                        st.write(f"**Data inserimento a sistema:** {row['created_at']}")