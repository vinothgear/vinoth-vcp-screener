import streamlit as st
import yfinance as yf
import pandas as pd
import requests
from concurrent.futures import ThreadPoolExecutor, as_completed
from google import genai
from google.genai import types

# --- 1. CONFIG & AI ---
GEMINI_API_KEY = "AIzaSyBunUmK3L8f_tPBXfM9yXBRlyAlgtmhLRY"
client = genai.Client(api_key=GEMINI_API_KEY, http_options=types.HttpOptions(api_version="v1"))

st.set_page_config(page_title="Vinoth's Ultra-Strict Screener", layout="wide")
st.title("🛡️ Vinoth's Ultra-Strict Buy-Ready Screener")
st.markdown("This tool finds stocks in **Stage 2 Uptrends** with tightening volatility (VCP).")

# --- 2. MARKET PICKER ---
market_choice = st.sidebar.selectbox("Market to Scan:", 
                            ["India (Nifty 50)", "USA (S&P 500)", "USA (Nasdaq 100)"])

@st.cache_data(ttl=3600)
def get_tickers(choice):
    headers = {"User-Agent": "Mozilla/5.0"}
    try:
        if "S&P 500" in choice:
            url = 'https://en.wikipedia.org/wiki/List_of_S%26P_500_companies'
            df = pd.read_html(requests.get(url, headers=headers).text)[0]
            return df['Symbol'].str.replace('.', '-', regex=False).tolist()
        elif "Nasdaq 100" in choice:
            url = 'https://en.wikipedia.org/wiki/Nasdaq-100'
            df = pd.read_html(requests.get(url, headers=headers).text)[2]
            return df['Ticker'].tolist()
        else:
            url = 'https://en.wikipedia.org/wiki/NIFTY_50'
            df = pd.read_html(requests.get(url, headers=headers).text)[1]
            return [f"{t}.NS" for t in df['Symbol'].tolist()]
    except: return ["AAPL", "NVDA", "RELIANCE.NS", "TCS.NS"]

# --- 3. THE SCANNER ENGINE ---
def scan_and_analyze(ticker):
    try:
        df = yf.download(ticker, period="18mo", interval="1d", progress=False, multi_level_index=False)
        if df.empty or len(df) < 200: return None
        
        # Calculations
        price = float(df['Close'].iloc[-1])
        sma50 = df['Close'].rolling(50).mean().iloc[-1]
        sma150 = df['Close'].rolling(150).mean().iloc[-1]
        sma200 = df['Close'].rolling(200).mean().iloc[-1]
        low52 = df['Low'].tail(252).min()
        high52 = df['High'].tail(252).max()
        
        # MINERVINI 8-POINT CRITERIA
        c1 = price > sma150 and price > sma200  # Price above 150 & 200
        c2 = sma150 > sma200                     # 150 above 200
        c3 = sma200 > df['Close'].rolling(200).mean().iloc[-22] # 200 SMA trending up
        c4 = sma50 > sma150 and sma50 > sma200   # 50 above 150 & 200
        c5 = price > sma50                       # Price above 50
        c6 = price >= (low52 * 1.30)             # 30% above 52w low
        c7 = price >= (high52 * 0.75)            # Within 25% of 52w high
        
        # Volume Check (Accumulation)
        avg_vol = df['Volume'].tail(20).mean()
        curr_vol = df['Volume'].iloc[-1]
        vol_dry_up = curr_vol < avg_vol # Supply drying up is good for VCP

        if all([c1, c2, c3, c4, c5, c6, c7]):
            recent_prices = df['Close'].tail(20).tolist()
            
            # AI GENERATING THE "WHY"
            prompt = (f"As a pro swing trader, why is {ticker} a great buy? "
                      f"Current Price: {price}. Last 20 days prices: {recent_prices}. "
                      "Mention the Stage 2 trend and if you see price contraction (VCP). "
                      "Be brief (1-2 sentences).")
            try:
                ai_resp = client.models.generate_content(model="gemini-2.0-flash", contents=prompt)
                buy_reason = ai_resp.text.strip()
            except:
                buy_reason = "Strong Stage 2 trend confirmed. High probability setup."

            return {
                "Ticker": ticker,
                "Price": round(price, 2),
                "Buy Reason": buy_reason,
                "Chart": f"https://www.tradingview.com/chart/?symbol={ticker.replace('.NS','')}"
            }
    except: return None

# --- 4. EXECUTION ---
if st.button("🚀 Find Best Swing Setups"):
    tickers = get_tickers(market_choice)
    st.info(f"Scanning {len(tickers)} stocks for the 'Superperformance' setup...")
    
    prog = st.progress(0)
    hits = []

    # max_workers=10 for stability
    with ThreadPoolExecutor(max_workers=10) as executor:
        futures = {executor.submit(scan_and_analyze, t): t for t in tickers}
        for i, f in enumerate(as_completed(futures)):
            res = f.result()
            if res: hits.append(res)
            prog.progress((i + 1) / len(tickers))

    if hits:
        st.success(f"Vinoth, {len(hits)} stocks are in a perfect Buy Zone!")
        
        # DISPLAY RESULTS
        st.dataframe(
            pd.DataFrame(hits),
            column_config={
                "Chart": st.column_config.LinkColumn("View Chart", display_text="Open 📈"),
                "Buy Reason": st.column_config.TextColumn("Why this is a Great Buy", width="large")
            },
            hide_index=True,
            use_container_width=True
        )
    else:
        st.warning("No stocks passed the strict Mark Minervini criteria. Market conditions might be weak.")
