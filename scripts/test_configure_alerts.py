import unittest

from scripts.configure_alerts import configuration


class AlertConfigurationTest(unittest.TestCase):
    def test_unconfigured_is_not_silently_accepted(self):
        with self.assertRaises(ValueError):
            configuration({}, "")
        self.assertEqual(configuration({}, "", allow_unconfigured=True)["receivers"], [{"name": "operator"}])

    def test_webhook_secret_stays_in_file_and_redirects_disabled(self):
        value = configuration({}, "https://alerts.example.com/hook?token=private-secret")
        self.assertNotIn("private-secret", str(value))
        self.assertFalse(value["receivers"][0]["webhook_configs"][0]["http_config"]["follow_redirects"])
        for url in ("http://alerts.example.com", "https://user:pass@alerts.example.com", "https://alerts.example.com/#private"):
            with self.assertRaises(ValueError):
                configuration({}, url)

    def test_email_requires_starttls_and_file_password(self):
        values = {"ALERT_EMAIL_TO": "operator@example.com", "SMTP_FROM": "accounts@example.com", "SMTP_HOST": "smtp.example.com", "SMTP_USERNAME": "sender"}
        email = configuration(values, "")["receivers"][0]["email_configs"][0]
        self.assertEqual(email["auth_password_file"], "/run/secrets/smtp_password")
        with self.assertRaises(ValueError):
            configuration({**values, "SMTP_SSL": "true"}, "")
