from django import forms
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError


class Email(forms.Form):
    email = forms.EmailField(
        max_length=150, error_messages={"invalid": "Informe um e-mail válido."}
    )

    def clean_email(self):
        return self.cleaned_data["email"].lower()


class Entrar(Email):
    senha = forms.CharField(strip=False, max_length=256)


class NovaSenha(forms.Form):
    senha = forms.CharField(strip=False, min_length=8, max_length=256)
    confirmacao = forms.CharField(strip=False, max_length=256)

    def clean(self):
        dados = super().clean()
        if "senha" in dados and dados["senha"] != dados.get("confirmacao"):
            raise ValidationError("As senhas não coincidem.")
        return dados

    def senha_valida(self, usuario):
        try:
            validate_password(self.cleaned_data["senha"], usuario)
        except ValidationError as exc:
            self.add_error("senha", exc)
            return False
        return True


class Cadastro(Email, NovaSenha):
    nome = forms.CharField(max_length=90, min_length=2)


class Link(forms.Form):
    uid = forms.UUIDField()
    token = forms.CharField(max_length=128)


class Redefinir(Link, NovaSenha):
    pass


class Alterar(NovaSenha):
    atual = forms.CharField(strip=False, max_length=256)
