"""Configura o token do Mercado Livre no Windows Credential Manager.

Uso (terminal do próprio usuário — nunca cole o token no chat):
    .venv\\Scripts\\python.exe configure_ml_token.py

Entrada mascarada (getpass). Digite REMOVE para apagar o token salvo.
O valor nunca é impresso nem gravado em arquivos do projeto.
"""

import ctypes
import getpass
import sys

TARGET = "AffiliateAlphaLab/mercadolivre-token"


class CREDENTIAL(ctypes.Structure):
    _fields_ = [
        ("Flags", ctypes.c_uint32), ("Type", ctypes.c_uint32), ("TargetName", ctypes.c_wchar_p),
        ("Comment", ctypes.c_wchar_p), ("LastWritten", ctypes.c_uint64),
        ("CredentialBlobSize", ctypes.c_uint32), ("CredentialBlob", ctypes.POINTER(ctypes.c_ubyte)),
        ("Persist", ctypes.c_uint32), ("AttributeCount", ctypes.c_uint32),
        ("Attributes", ctypes.c_void_p), ("TargetAlias", ctypes.c_wchar_p),
        ("UserName", ctypes.c_wchar_p),
    ]


def write(target, value):
    advapi = ctypes.WinDLL("Advapi32.dll", use_last_error=True)
    if value is None:
        advapi.CredDeleteW(target, 1, 0)
        return
    encoded = value.encode("utf-8")
    blob = (ctypes.c_ubyte * len(encoded)).from_buffer_copy(encoded)
    item = CREDENTIAL()
    item.Type = 1
    item.TargetName = target
    item.CredentialBlobSize = len(encoded)
    item.CredentialBlob = ctypes.cast(blob, ctypes.POINTER(ctypes.c_ubyte))
    item.Persist = 2
    item.UserName = "Affiliate Alpha Lab"
    if not advapi.CredWriteW(ctypes.byref(item), 0):
        raise ctypes.WinError(ctypes.get_last_error())


def main():
    if sys.platform != "win32":
        print("Este helper usa o Windows Credential Manager.", file=sys.stderr)
        return 2
    token = getpass.getpass(
        "Token do Mercado Livre (app gratuito em developers.mercadolibre.com.br; "
        "Enter mantém o atual, digite REMOVE para apagar): ")
    if token.upper() == "REMOVE":
        write(TARGET, None)
        print("Token removido do Credential Manager.")
    elif token.strip():
        write(TARGET, token.strip())
        print("Token salvo com segurança no Credential Manager.")
    else:
        print("Nada alterado (token atual mantido).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
