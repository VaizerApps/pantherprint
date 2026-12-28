#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Pinned public release key and detached signature verification.
RELEASE_SIGNER = 'A8580AA9BBC5548A5147EFE77397A8A7D6DF0C5B'
RELEASE_KEY_B64 = 'mQINBGsR0gMBEADHbR/YaIIpz/rlPvLwYkT1R7WAG6icciL3r3PeOtOdKgFJYHXoDWvE26l4kF/JVR7VlDYHVsK4knd/u67NReIH20jRctvG5Sy/edqUO+BJC7P15shMZrOkmxnCMCC6vl/xy4Y3EwL6xPkxaxD3hWncSIZuSvf44288p8X3NXa05OmMDPTfh+XV8n4EKHAuOaa6QOdLyzif84wcpakbrMfqRVQ6ZwpJ2CWsM8v7EveYsOuQD5GaO9MaWTCPftEUEMbfoELBILDioZC/livqB6xEHwEZIWUrAdEHhE4F3XMG4xVDlD93+pS3hJf16ZOzlR0LGjadsmtELAmr3rWOQmMkM6iDMKJEuC9D4nkHq3KmS0wBsz7VxPSdABOK3gVvne6yHXRcPGauMog8KTj4krYkn4zfprK0Osgf7UgJmc4udV9mCWTCTp/u0WAe7dc6G18FFbhYKj0Ml7Bf4D44ashWRNuA2TJ3XEemnTFPOYLpjqwxfdf0aLN/TagfdI1MLQMNWZtRzg54hxVMikwqdIFN7dqQb5HBjt2+SFjcnp5znc7uit6N1OfnpUbKvitfhnMn9lPHBUWQoD20zdj2UwKJ5l4+xpo9k0xQYPYo4SyY7/9oyIp8Sv2cQQIkd55L1MTlhvCqFveUm/uKewHyQyO7vFWANFJN6SO1aMEH+8JihQARAQABtBxQYW50aGVyUHJpbnQgUmVsZWFzZSBTaWduaW5niQJYBBMBCABCFiEEqFgKqbvFVIpRR+/nc5eop9bfDFsFAmsR0gMCGwMFCQPCZwAFCwkIBwIDIgIBBhUKCQgLAgQWAgMBAh4HAheAAAoJEHOXqKfW3wxbDoIP/0XiWJ1XKCxTqdmayXxYYMlw9Bz3vOBzg1wPdgkkBaDEbREVK1C+pkIHffRSW16rKfiYbNPS4LIUVssx8AaOJnKnO4AK1eFDQDONosthuknLUU3ZjsG0k5nJ1VhqKZnv3Huy004DssHxjg26MM3vRgsr191dHZyzdGm7NiSabI2F5QN7tR8ywL4pEt5eCBy065Glvskfl4K+akV7SZQrCBaq7h459/LpiZ0KJpozhxPmn+nOZ7AmP+Iq/ix297iPvzevYjz/7uT8HfbBBHI4IodqL4xVmsBS6iQYXAOag9JlgFTQO4MqyAMwEu6OWxjxdDIlp4kBYFO0vS7FQB61367X0u2mvu6PFrnLUsVSFDgsJH1kPPh042QjixBPhNyuIc5oLLL5F3LK1NoDtz8Pqu4TiIHDbapMHrsmulsn7nUOzKbY23DB4BbNan4j/1gq9xdYb3bFtW1MPXcthkh+NtjLCk48UeZgHBVYGuMtJ7SKFpgoGPx5lIM3jovhD9Wg87fBVzZpJsZdXXPQ0nlt66nTZ55ULHX/4zcS6rCn0BpRiac1e1XVOBY6QU3hrUngkqe6jI90yjls0HOwYlSfGf10WI1uZipy7WY3cOoxsGS16utE2f+e0YB+5B+z9i4REhe/baoBpyIZjVx/W9MFmK9YnIMMlymnPJe1gk+Y7eCN'

def verify_release_signature(payload, signature):
    """Verify detached signatures against the pinned public key in a private home."""
    import base64
    import shutil
    import subprocess
    import tempfile
    from pathlib import Path

    if not signature.startswith(b"-----BEGIN PGP SIGNATURE-----") or len(signature) > 16384:
        raise ValueError("signature")
    gpgv = shutil.which("gpgv")
    gpg = None if gpgv else shutil.which("gpg")
    if not gpgv and not gpg:
        raise ValueError("verifier")
    with tempfile.TemporaryDirectory(prefix="pantherprint-verify-") as directory:
        root = Path(directory)
        key = root / "release.gpg"
        key.write_bytes(base64.b64decode(RELEASE_KEY_B64))
        data, sig = root / "data", root / "data.asc"
        data.write_bytes(payload)
        sig.write_bytes(signature)
        if gpgv:
            command = [gpgv, "--homedir", directory, "--keyring", str(key),
                       "--status-fd", "1", str(sig), str(data)]
        else:
            command = [gpg, "--no-options", "--batch", "--homedir", directory,
                       "--no-default-keyring", "--keyring", str(key),
                       "--no-auto-key-retrieve", "--status-fd", "1",
                       "--verify", str(sig), str(data)]
        try:
            result = subprocess.run(command, stdin=subprocess.DEVNULL,
                                    stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                    timeout=12, check=False)
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise ValueError("verifier") from exc
        statuses = [line.split() for line in result.stdout.decode("ascii", "replace").splitlines()
                    if line.startswith("[GNUPG:] ")]
        invalid = {"BADSIG", "ERRSIG", "EXPSIG", "EXPKEYSIG", "REVKEYSIG",
                   "KEYEXPIRED", "SIGEXPIRED", "NO_PUBKEY"}
        if (result.returncode or any(len(x) > 1 and x[1] in invalid for x in statuses)
                or not any(len(x) > 2 and x[1] == "VALIDSIG" and x[2] == RELEASE_SIGNER for x in statuses)):
            raise ValueError("signature")
