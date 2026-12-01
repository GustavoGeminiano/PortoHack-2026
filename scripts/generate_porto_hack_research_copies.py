"""Generate personalized LinkedIn outreach for Porto Hack Santos 2026 research.

Read a public Google Sheet or local CSV, then generate messages through a local
Ollama or OpenAI-compatible model. A deterministic fallback also works offline.
Messages are generated as files; this script does not send them to contacts.
"""
import argparse
import csv
import io
import json
import os
import re
import urllib.error
import urllib.request
from typing import Any, Dict, List, Optional

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
SPREADSHEET_ID = "1qqUuL_BPBLisC2RY3F49KLiPipvRnM7GCnJi641POes"
DEFAULT_SHEET_URL = f"https://docs.google.com/spreadsheets/d/{SPREADSHEET_ID}/export?format=csv"
FORM_URL = "https://forms.gle/PoAQ17cF3WRFpFXLA"
BASE_COPY = (
    "Hello, {name}! I am with Fatec and Porto Hack 2026 (ABTRA/AmiGU). "
    "We are researching the effects of DUIMP at the Port of Santos. "
    "Could you contribute to our three-minute survey? {link}"
)

# Source-sheet aliases are preserved for compatibility with existing responses.
COLUMN_ALIASES = {
    "Nome": "Name", "Cargo": "Role", "Empresa": "Company",
    "Senioridade": "Seniority", "Segmento_Inferido": "Inferred_Segment",
    "Tamanho da Empresa": "Company_Size", "Conexao_Comum": "Mutual_Connection",
    "Perfil LinkedIn": "LinkedIn_Profile", "Canal de Abordagem": "Outreach_Channel",
    "Data de Envio": "Sent_Date", "Notas / Observações": "Notes",
    "Status_Envio": "Sending_Status", "Prioridade": "Priority",
}
SAMPLE_LEADS = [
    {
        "Name": "Carlos Eduardo Silveira", "Role": "Customs Clearance Manager",
        "Company": "Comissária Marítima Santista", "Seniority": "Management",
        "Inferred_Segment": "Customs Brokerage", "Company_Size": "Medium",
        "Mutual_Connection": "Giulia Granado",
        "LinkedIn_Profile": "https://www.linkedin.com/in/carlos-silveira-comex",
        "Outreach_Channel": "LinkedIn Direct Message", "Sent_Date": "",
        "Notes": "Specialist in the Siscomex-to-DUIMP transition and Product Catalog registration.",
        "Sending_Status": "Pending", "Priority": "High",
    },
    {
        "Name": "Mariana Fonseca", "Role": "Logistics and Storage Coordinator",
        "Company": "Terminal Retroportuário Santos", "Seniority": "Coordination",
        "Inferred_Segment": "Dry Port Terminal", "Company_Size": "Large",
        "Mutual_Connection": "",
        "LinkedIn_Profile": "https://www.linkedin.com/in/mariana-fonseca-log",
        "Outreach_Channel": "LinkedIn InMail", "Sent_Date": "",
        "Notes": "Works directly with gate scheduling and full and empty container handling.",
        "Sending_Status": "Pending", "Priority": "High",
    },
    {
        "Name": "Rodrigo Mendes", "Role": "Supply Chain Director",
        "Company": "Importadora Nacional de Eletrônicos", "Seniority": "Executive",
        "Inferred_Segment": "Direct Importer", "Company_Size": "Large",
        "Mutual_Connection": "Arthur",
        "LinkedIn_Profile": "https://www.linkedin.com/in/rodrigo-mendes-supply",
        "Outreach_Channel": "LinkedIn Direct Message", "Sent_Date": "",
        "Notes": "Focuses on cash flow, storage versus quay costs, and demurrage risk.",
        "Sending_Status": "Pending", "Priority": "High",
    },
]


def remove_emojis(text: str) -> str:
    pattern = re.compile(
        "[\U0001f600-\U0001f64f\U0001f300-\U0001f5ff\U0001f680-\U0001f6ff"
        "\U0001f1e0-\U0001f1ff\U00002702-\U000027b0\U000024c2-\U0001f251"
        "\U0001f900-\U0001f9ff\U0001fa70-\U0001faff]+", flags=re.UNICODE
    )
    return re.sub(r" +", " ", pattern.sub("", text)).strip()


def get_first_name(full_name: str) -> str:
    return full_name.strip().split()[0].capitalize() if full_name.strip() else "Colleague"


def load_spreadsheet_data(source: str) -> List[Dict[str, str]]:
    """Load UTF-8 CSV from a Google Sheets URL or local file."""
    try:
        if source.startswith(("http://", "https://")):
            match = re.search(r"/d/([a-zA-Z0-9-_]+)", source)
            if match:
                source = f"https://docs.google.com/spreadsheets/d/{match.group(1)}/export?format=csv"
            print(f"Downloading spreadsheet: {source}")
            request = urllib.request.Request(source, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(request, timeout=15) as response:
                content = response.read().decode("utf-8-sig", errors="replace")
        else:
            print(f"Reading local CSV: {source}")
            with open(source, encoding="utf-8-sig", errors="replace") as stream:
                content = stream.read()
    except (urllib.error.URLError, OSError) as error:
        print(f"Could not read spreadsheet: {error}")
        return []
    rows = list(csv.reader(io.StringIO(content)))
    if not rows:
        print("The spreadsheet is empty.")
        return []
    headers = [COLUMN_ALIASES.get(column.strip(), column.strip()) for column in rows[0]]
    return [
        {column: row[i].strip() if i < len(row) else "" for i, column in enumerate(headers)}
        for row in rows[1:] if any(value.strip() for value in row)
    ]


def build_personalization_prompt(lead: Dict[str, str]) -> str:
    first_name = get_first_name(lead.get("Name", ""))
    return f"""You are a DataWave researcher at Porto Hack Santos 2026, representing Fatec and ABTRA/AmiGU.
Adapt this LinkedIn outreach message for the professional below.
BASE MESSAGE:
{BASE_COPY.format(name=first_name, link=FORM_URL)}
PROFESSIONAL DETAILS:
{json.dumps(lead, ensure_ascii=False, indent=2)}
GUIDELINES:
1. Preserve the message's purpose and brevity; avoid excessive corporate language.
2. Write at most three or four short sentences suitable for a direct message or InMail.
3. Explain why this person's role, company, or operational segment makes their experience
   valuable, considering clearance, product catalogs, cash flow, gate scheduling, or demurrage.
4. Mention a mutual connection briefly and naturally, if provided.
5. Include {FORM_URL} and the names Fatec, Porto Hack 2026, ABTRA/AmiGU, DUIMP, and Port of Santos.
6. Never use emojis. Write in English.
7. Return only the final message, without quotation marks or commentary."""


def generate_fallback_copy(lead: Dict[str, str]) -> str:
    first_name = get_first_name(lead.get("Name", ""))
    role = lead.get("Role", "").lower()
    segment = lead.get("Inferred_Segment", "").lower()
    connection = lead.get("Mutual_Connection", "").strip()
    greeting = f"Hello, {first_name}!"
    if connection:
        greeting += f" I noticed we share a connection with {connection}."
    # Accept source-language role values from the external spreadsheet too.
    if any(k in role for k in ["customs", "clearance", "despach", "aduaneir"]) or any(k in segment for k in ["broker", "comiss"]):
        context = "Your frontline experience with the DUIMP transition, Product Catalog, and customs clearance in Santos is invaluable."
    elif any(k in role for k in ["storage", "logist", "armazen", "logíst", "terminal", "porto"]) or "terminal" in segment:
        context = "Your experience with operational bottlenecks, gate windows, and cargo handling at the Port of Santos would enrich our research."
    elif any(k in role for k in ["supply", "director", "purchas", "diret", "compr", "import"]) or "import" in segment:
        context = "Your strategic perspective on DUIMP, cash flow, taxes, and the choice between quay clearance and dry port storage is essential."
    else:
        context = "We are mapping real cost, timing, and operational bottlenecks with professionals who work in foreign trade."
    return remove_emojis(
        f"{greeting} I am with Fatec and the DataWave team at Porto Hack Santos 2026 (ABTRA/AmiGU), "
        f"researching DUIMP's effects at the Port of Santos. {context} "
        f"Could you contribute to our three-minute field survey? {FORM_URL}"
    )


def call_local_llm(prompt: str, provider: str = "ollama", model: str = "llama3",
                   endpoint: Optional[str] = None, timeout: int = 40) -> Optional[str]:
    if provider == "ollama":
        url = endpoint or "http://localhost:11434/api/generate"
        payload = {"model": model, "prompt": prompt, "stream": False,
                   "options": {"temperature": 0.6, "top_p": 0.9}}
    elif provider in ("lmstudio", "openai", "vllm", "localai"):
        url = endpoint or "http://localhost:1234/v1/chat/completions"
        payload = {"model": model, "messages": [
            {"role": "system", "content": "Write professional LinkedIn messages in English. Never use emojis."},
            {"role": "user", "content": prompt}], "temperature": 0.6}
    else:
        print(f"Unsupported provider: {provider}")
        return None
    request = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"),
                                     headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            result = json.loads(response.read().decode("utf-8"))
        text = result.get("response", "") if provider == "ollama" else result.get("choices", [{}])[0].get("message", {}).get("content", "")
        return remove_emojis(text).strip()
    except Exception:
        return None


def save_results(records: List[Dict[str, Any]], csv_path: Optional[str] = None,
                 markdown_path: Optional[str] = None) -> None:
    if not records:
        print("No records to save.")
        return
    csv_path = csv_path or os.path.join(SCRIPT_DIR, "generated_research_outreach.csv")
    markdown_path = markdown_path or os.path.join(SCRIPT_DIR, "generated_research_outreach.md")
    columns = list(dict.fromkeys(key for record in records for key in record))
    with open(csv_path, "w", newline="", encoding="utf-8-sig") as stream:
        writer = csv.DictWriter(stream, fieldnames=columns)
        writer.writeheader()
        writer.writerows(records)
    lines = ["# Field Research Outreach - Porto Hack Santos 2026", "",
             "**Team:** DataWave (ABTRA / AmiGU / Fatec Rubens Lara)",
             f"**Survey:** {FORM_URL}", f"**Contacts processed:** {len(records)}", ""]
    for i, record in enumerate(records, 1):
        lines += [f"## {i}. {record.get('Name', 'Contact')} ({record.get('Company', 'Not provided')})",
                  f"- **Role:** {record.get('Role', 'Not provided')}",
                  f"- **Segment:** {record.get('Inferred_Segment', 'Not provided')}",
                  f"- **LinkedIn:** {record.get('LinkedIn_Profile', '')}",
                  f"- **Sending status:** {record.get('Sending_Status', 'Pending')}", "",
                  "**Suggested outreach:**", "```text", record.get("Personalized_Copy", ""), "```", ""]
    with open(markdown_path, "w", encoding="utf-8") as stream:
        stream.write("\n".join(lines))
    print(f"Saved CSV: {csv_path}")
    print(f"Saved Markdown report: {markdown_path}")


def main():
    parser = argparse.ArgumentParser(description="Generate English LinkedIn research outreach using a local LLM.")
    parser.add_argument("--source", default=DEFAULT_SHEET_URL, help="Public Google Sheets URL or local CSV path.")
    parser.add_argument("--provider", choices=["ollama", "lmstudio", "openai"], default="ollama", help="Local model provider.")
    parser.add_argument("--model", default="llama3", help="Local model name, such as llama3, mistral, or qwen2.5.")
    parser.add_argument("--endpoint", help="Custom local LLM endpoint URL.")
    parser.add_argument("--sample", action="store_true", help="Use simulated sample contacts.")
    parser.add_argument("--dry-run", action="store_true", help="Generate with deterministic rules without contacting an LLM.")
    args = parser.parse_args()
    records = [dict(lead) for lead in SAMPLE_LEADS] if args.sample else load_spreadsheet_data(args.source)
    if not records:
        print("No contacts found; using sample contacts for demonstration.")
        records = [dict(lead) for lead in SAMPLE_LEADS]
    output = []
    for i, lead in enumerate(records, 1):
        print(f"[{i}/{len(records)}] Processing {lead.get('Name', 'Contact')}")
        copy = None if args.dry_run else call_local_llm(build_personalization_prompt(lead), args.provider, args.model, args.endpoint)
        output.append({**lead, "Personalized_Copy": copy or generate_fallback_copy(lead)})
    save_results(output)
    print("Completed successfully.")


if __name__ == "__main__":
    main()
