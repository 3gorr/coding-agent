"""Remove credentials before storage or display; does not request hidden reasoning."""
import os
import re


def redact(value):
    if isinstance(value, dict):
        return {k: ('[REDACTED]' if re.search(r'(api.?key|authorization|password|secret|token)$', k, re.I)
                    and not k.endswith('_tokens') else redact(v)) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [redact(x) for x in value]
    if isinstance(value, str):
        for key, secret in os.environ.items():
            if re.search(r'(TOKEN|KEY|SECRET|PASSWORD)$', key) and len(secret) >= 8:
                value = value.replace(secret, '[REDACTED]')
        value = re.sub(r'(?i)(Bearer\s+)[\w.\-]+', r'\1[REDACTED]', value)
        value = re.sub(r'(?i)([?&](?:token|key|signature|credential|x-amz-signature)=)[^&\s]+', r'\1[REDACTED]', value)
    return value
