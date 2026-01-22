import os
import re
import time
import difflib
import unicodedata
import requests
from typing import Dict, List, Optional
from CNPJA import extract_record_info, search_offices_by_cep

try:
    from openpyxl import Workbook
except ImportError:
    Workbook = None

API_KEY = os.getenv("GOOGLE_API_KEY")
PLACES_URL = "https://maps.googleapis.com/maps/api/place/textsearch/json"
DETAILS_URL = "https://maps.googleapis.com/maps/api/place/details/json"
MAX_PAGES = 3
MAX_COMPANIES = 3
ACTIVE_STATUS_ID = "2"
NAME_SIMILARITY_THRESHOLD = 0.80


# Normaliza CEP para 8 digitos e valida o formato.
def sanitize_cep(raw: str) -> str:
    digits = re.sub(r"\D", "", raw or "")
    if len(digits) != 8:
        raise ValueError("CEP deve ter 8 digitos")
    return digits


# Normaliza texto para comparacao de nomes.
def normalize_name(text: str) -> str:
    normalized = unicodedata.normalize("NFKD", text or "")
    ascii_text = normalized.encode("ascii", "ignore").decode("ascii")
    ascii_text = re.sub(r"[^a-z0-9]+", " ", ascii_text.lower()).strip()
    return ascii_text


# Calcula o score de similaridade entre dois textos.
def name_similarity(a: str, b: str) -> float:
    if not a or not b:
        return 0.0
    return difflib.SequenceMatcher(None, a, b).ratio()


# Normaliza telefone para comparacao (somente digitos).
def normalize_phone_digits(text: str) -> str:
    digits = re.sub(r"\D", "", text or "")
    if digits.startswith("55") and len(digits) > 11:
        digits = digits[2:]
    return digits


# Extrai telefones do registro do CNPJA como lista de digitos.
def extract_cnpj_phones(rec: Dict[str, str]) -> List[str]:
    phones: List[str] = []
    for phone in rec.get("phones") or []:
        area = str(phone.get("area") or "")
        number = str(phone.get("number") or "")
        digits = normalize_phone_digits(f"{area}{number}")
        if digits:
            phones.append(digits)
    if phones:
        return phones
    info_phone = extract_record_info(rec).get("telefone", "")
    for part in re.split(r"[;,/]", info_phone or ""):
        digits = normalize_phone_digits(part)
        if digits:
            phones.append(digits)
    return phones


# Indica se o email parece ser de contabilidade.
def is_accounting_email(email: str) -> bool:
    return "cont" in (email or "").lower()


# Gera um nome de arquivo seguro a partir do texto informado.
def slugify_filename(text: str) -> str:
    normalized = unicodedata.normalize("NFKD", text or "")
    ascii_text = normalized.encode("ascii", "ignore").decode("ascii")
    ascii_text = ascii_text.lower().strip()
    slug = re.sub(r"[^a-z0-9]+", "_", ascii_text).strip("_")
    return slug or "resultado"


# Monta o nome do arquivo Excel com base no tipo e local.
def build_excel_filename(tipo: str, local: str) -> str:
    base = f"{tipo}_{local}"
    return f"{slugify_filename(base)}.xlsx"


# Grava os dados em um arquivo Excel.
def write_excel(rows: List[Dict[str, str]], filename: str) -> bool:
    if Workbook is None:
        print("openpyxl nao esta instalado. Execute: pip install openpyxl")
        return False

    headers = [
        "Nome da Empresa",
        "Endereço",
        "Número",
        "CEP",
        "Telefone_Google",
        "Possível_CNPJ",
        "Empresa_CNPJ",
        "Proprietário",
        "E-mail",
        "Telefone_CNPJ",
    ]
    wb = Workbook()
    ws = wb.active
    ws.title = "dados"
    ws.append(headers)
    for row in rows:
        ws.append([row.get(h, "") for h in headers])
    wb.save(filename)
    return True


# Busca lugares no Google Places com paginacao.
def fetch_places(query: str, max_pages: int = MAX_PAGES) -> List[Dict[str, str]]:
    params = {"query": query, "key": API_KEY, "language": "pt-BR"}
    results: List[Dict[str, str]] = []
    page = 0

    while True:
        page += 1
        resp = requests.get(PLACES_URL, params=params, timeout=30)
        resp.raise_for_status()
        payload = resp.json()
        for item in payload.get("results", []):
            place_id = item.get("place_id")
            if place_id:
                results.append(
                    {
                        "place_id": place_id,
                        "name": item.get("name") or "",
                        "address": item.get("formatted_address") or "",
                    }
                )
        next_token = payload.get("next_page_token")
        if not next_token or page >= max_pages:
            break
        time.sleep(2)
        params = {"pagetoken": next_token, "key": API_KEY, "language": "pt-BR"}

    return results


# Busca telefone do lugar via Google Places Details.
def fetch_phone(place_id: str) -> Optional[str]:
    params = {
        "place_id": place_id,
        "fields": "formatted_phone_number",
        "key": API_KEY,
        "language": "pt-BR",
    }
    resp = requests.get(DETAILS_URL, params=params, timeout=30)
    resp.raise_for_status()
    data = resp.json().get("result", {})
    return data.get("formatted_phone_number")


# Consulta o CNPJA e filtra apenas empresas ativas com fallback.
def search_cnpj_matches(
    cep_digits: str,
    numero: str,
    google_name: Optional[str] = None,
    google_phone: Optional[str] = None,
) -> List[Dict[str, str]]:
    matches = search_offices_by_cep(cep_digits, numero)
    active = [rec for rec in matches if is_active_office(rec)]
    if not google_name and not google_phone:
        return active

    google_name_norm = normalize_name(google_name or "")
    google_phone_norm = normalize_phone_digits(google_phone or "")
    filtered: List[Dict[str, str]] = []
    for rec in active:
        info = extract_record_info(rec)
        company_name_norm = normalize_name(info.get("empresa") or "")
        name_ok = False
        if google_name_norm and company_name_norm:
            name_ok = name_similarity(google_name_norm, company_name_norm) >= NAME_SIMILARITY_THRESHOLD
        phone_ok = False
        if google_phone_norm:
            for phone_digits in extract_cnpj_phones(rec):
                if phone_digits == google_phone_norm:
                    phone_ok = True
                    break
        if name_ok or phone_ok:
            filtered.append(rec)

    return filtered if filtered else active


# Interpreta o status de atividade a partir do registro do CNPJA.
def is_active_office(rec: Dict[str, str]) -> bool:
    status = rec.get("status")
    if isinstance(status, dict):
        status_id = status.get("id")
        if status_id is not None:
            return str(status_id) == ACTIVE_STATUS_ID
        status_text = status.get("text") or status.get("label")
        if status_text:
            return str(status_text).strip().lower() == "ativa"
    elif isinstance(status, str):
        return status.strip().lower() == "ativa"

    status_id = rec.get("statusId") or rec.get("status_id")
    if status_id is not None:
        return str(status_id) == ACTIVE_STATUS_ID
    return False


# Imprime dados principais de CNPJs retornados pelo CNPJA.
def print_cnpj_matches(matches: List[Dict[str, str]]) -> None:
    if not matches:
        print("CNPJ: nao encontrado")
        return

    print("CNPJ(s) ativos encontrados no CNPJA:")
    for idx, rec in enumerate(matches, start=1):
        info = extract_record_info(rec)
        print(f"[{idx}]")
        print(f"CNPJ: {info['cnpj'] or 'nao informado'}")
        print(f"Empresa: {info['empresa'] or 'nao informado'}")
        print(f"Proprietario: {info['proprietario']}")
        print(f"Email: {info['email']}")
        print(f"Telefone: {info['telefone']}")
        if idx < len(matches):
            print("-" * 20)


# Orquestra entrada do usuario, busca no Google e consulta no CNPJA.
def main() -> None:
    if not API_KEY:
        print("Defina a variavel GOOGLE_API_KEY antes de executar.")
        return

    tipo = input("Digite o tipo de empresa (ex: restaurantes): ").strip()
    local = input("Digite a localizacao (ex: santos): ").strip()
    if not tipo or not local:
        print("Tipo e localizacao sao obrigatorios.")
        return

    query = f"{tipo} em {local}"
    places = fetch_places(query)
    if not places:
        print("Nenhum resultado encontrado.")
        return

    rows: List[Dict[str, str]] = []
    for place in places[:MAX_COMPANIES]:
        address = place["address"]
        parts = [p.strip() for p in address.split(",") if p.strip()]
        raw_num = parts[1] if len(parts) > 1 else ""
        num_match = re.search(r"\d{2,5}", raw_num)
        numero = num_match.group(0) if num_match else ""
        cep_raw = parts[-2] if len(parts) > 1 else ""
        try:
            cep_digits = sanitize_cep(cep_raw)
        except ValueError:
            cep_digits = ""
        phone = fetch_phone(place["place_id"])
        print(f"Nome: {place['name']}")
        print(f"Endereco: {address}")
        print(f"Numero: {numero or 'nao encontrado'}")
        print(f"CEP: {cep_digits or cep_raw or 'nao encontrado'}")
        print(f"Telefone: {phone or 'nao informado'}")
        matches: List[Dict[str, str]] = []
        if cep_digits and numero:
            try:
                matches = search_cnpj_matches(cep_digits, numero, place["name"], phone)
            except requests.RequestException as exc:
                print(f"Falha na chamada de API CNPJA: {exc}")
            else:
                print_cnpj_matches(matches)
        else:
            print("CNPJ: nao encontrado (CEP/numero incompleto)")

        base_row = {
            "Nome da Empresa": place["name"],
            "Endereço": address,
            "Número": numero or "nao encontrado",
            "CEP": cep_digits or cep_raw or "nao encontrado",
            "Telefone_Google": phone or "nao informado",
        }
        if matches:
            for rec in matches:
                info = extract_record_info(rec)
                email_value = info["email"]
                phone_value = info["telefone"]
                if is_accounting_email(email_value):
                    email_value = "nao encontrado"
                    phone_value = "nao encontrado"
                rows.append(
                    {
                        **base_row,
                        "Possível_CNPJ": info["cnpj"] or "nao encontrado",
                        "Empresa_CNPJ": info["empresa"] or "nao informado",
                        "Proprietário": info["proprietario"],
                        "E-mail": email_value,
                        "Telefone_CNPJ": phone_value,
                    }
                )
        else:
            rows.append(
                {
                    **base_row,
                    "Possível_CNPJ": "nao encontrado",
                    "Empresa_CNPJ": "nao informado",
                    "Proprietário": "nao informado",
                    "E-mail": "nao informado",
                    "Telefone_CNPJ": "nao informado",
                }
            )
        print("-" * 20)
        time.sleep(0.2)

    if rows:
        filename = build_excel_filename(tipo, local)
        if write_excel(rows, filename):
            print(f"Arquivo Excel salvo em: {filename}")
    else:
        print("Nenhum dado para gerar Excel.")


if __name__ == "__main__":
    try:
        main()
    except requests.RequestException as exc:
        print(f"Falha na chamada de API: {exc}")
