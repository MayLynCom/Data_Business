import os
import requests
from typing import Dict, List

CNPJ_API_KEY = os.getenv("CNPJJA_API_KEY")
SEARCH_URL = "https://api.cnpja.com/office"
USER_AGENT = "cnpja-client/1.0"
ACTIVE_STATUS_ID = "2"


# Busca todas as empresas no CNPJA pelo CEP e numero.
def search_offices_by_cep(
    cep_digits: str,
    numero: str,
) -> List[Dict[str, str]]:
    headers = {
        "Accept": "application/json",
        "Authorization": CNPJ_API_KEY,
        "User-Agent": USER_AGENT,
    }
    results: List[Dict[str, str]] = []
    next_token = None

    while True:
        if next_token:
            params = {"token": next_token}
        else:
            params = {
                "address.zip.in": cep_digits,
                "address.number.in": str(numero or "").strip(),
                "status.id.in": ACTIVE_STATUS_ID,
            }

        resp = requests.get(SEARCH_URL, headers=headers, params=params, timeout=30)
        resp.raise_for_status()
        data = resp.json()
        records = data.get("records", []) or []
        results.extend(records)
        next_token = data.get("next")

        if not next_token:
            break

    return results


# Extrai informacoes principais do registro retornado pela API.
def extract_record_info(rec: Dict[str, str]) -> Dict[str, str]:
    tax_id = rec.get("taxId") or ""
    company_data = rec.get("company") or {}
    company = company_data.get("name") or ""

    owners: List[str] = []
    members = company_data.get("members") or rec.get("members") or []
    for member in members:
        person = member.get("person") or {}
        name = person.get("name")
        if name:
            owners.append(name)
        agent_person = (member.get("agent") or {}).get("person") or {}
        agent_name = agent_person.get("name")
        if agent_name:
            owners.append(agent_name)
    owners = list(dict.fromkeys([o for o in owners if o]))
    owners_txt = "; ".join(owners) if owners else (company or "nao informado")

    emails = [e.get("address") for e in (rec.get("emails") or []) if e.get("address")]
    emails_txt = "; ".join(emails) if emails else "nao informado"

    phones: List[str] = []
    for phone in rec.get("phones") or []:
        area = str(phone.get("area") or "").strip()
        number = str(phone.get("number") or "").strip()
        if area and number:
            phones.append(f"({area}) {number}")
        elif number:
            phones.append(number)
    phones_txt = "; ".join(phones) if phones else "nao informado"

    return {
        "cnpj": tax_id,
        "empresa": company,
        "proprietario": owners_txt,
        "email": emails_txt,
        "telefone": phones_txt,
    }
