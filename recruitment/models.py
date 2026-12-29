from django.conf import settings
from django.db import models


class Vacancy(models.Model):
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    title = models.CharField(max_length=160)
    requirements = models.JSONField()
    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        permissions = [('screen_cv', 'Screen CVs in own recruitment workspace')]


class Application(models.Model):
    vacancy = models.ForeignKey(Vacancy, related_name='applications', on_delete=models.CASCADE)
    filename = models.CharField(max_length=255)
    digest = models.CharField(max_length=64)
    evidence = models.JSONField()
    analysis = models.JSONField(default=dict, blank=True)
    method = models.CharField(max_length=100)
    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['vacancy', 'digest'], name='unique_vacancy_cv')]


class Review(models.Model):
    STATES = ('Shortlist', 'Hold', 'Decline', 'Reopen')
    application = models.ForeignKey(Application, related_name='reviews', on_delete=models.CASCADE)
    reviewer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    decision = models.CharField(max_length=20)
    note = models.CharField(max_length=500)
    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-pk']
