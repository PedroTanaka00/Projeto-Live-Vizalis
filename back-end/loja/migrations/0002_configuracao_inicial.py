from django.db import migrations


def criar_configuracao(apps, schema_editor):
    configuracao = apps.get_model("loja", "Configuracao")
    configuracao.objects.using(schema_editor.connection.alias).get_or_create(
        pk=1, defaults={"modo": "teste", "validada": False}
    )


class Migration(migrations.Migration):
    dependencies = [("loja", "0001_initial")]
    operations = [migrations.RunPython(criar_configuracao, migrations.RunPython.noop)]
