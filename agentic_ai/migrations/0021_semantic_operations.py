from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [('agentic_ai', '0020_semantic_layer')]
    operations = [
        migrations.AlterField('semanticdataset', 'tool', models.ForeignKey(
            on_delete=models.CASCADE, to='agentic_ai.agenttool')),
        migrations.AddField('semanticdataset', 'domain', models.CharField(max_length=80, blank=True, default='')),
        migrations.AddField('semanticdataset', 'operation', models.SlugField(max_length=100, blank=True, default='')),
        migrations.AddField('semanticdataset', 'response_path', models.CharField(max_length=200, blank=True, default='')),
        migrations.AlterUniqueTogether('semanticdataset', {('tool', 'operation')}),
    ]
