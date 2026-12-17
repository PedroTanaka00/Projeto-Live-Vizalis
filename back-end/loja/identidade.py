import re
import unicodedata

from django.conf import settings
from django.utils.crypto import salted_hmac


def normalizar_nome(valor):
    texto = unicodedata.normalize("NFKD", " ".join(valor.casefold().split()))
    return "".join(c for c in texto if not unicodedata.combining(c))


def documento(valor):
    bruto = re.sub(r"[.\s/\-]", "", str(valor or "")).upper()
    return bruto if re.fullmatch(r"[0-9]{11}|[A-Z0-9]{12}[0-9]{2}", bruto) else ""


def indice_documento(valor):
    return (
        salted_hmac(
            "vizalis.documento", valor, secret=settings.FIELD_KEY, algorithm="sha256"
        ).hexdigest()
        if valor
        else ""
    )


def mascarar(valor):
    return "•••" + valor[-4:] if valor else ""
