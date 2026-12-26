"""Ephemeral TLS for loopback fixtures. Never change system trust or production code."""

import ssl
from datetime import UTC, datetime, timedelta
from ipaddress import ip_address
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID


class LabTLS:
    def __init__(self, root: Path, *, fixtures=False):
        root.mkdir(mode=0o700)
        issuer = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Disposable View lab")])
        key = ec.generate_private_key(ec.SECP256R1())
        now = datetime.now(UTC)
        builder = (
            x509.CertificateBuilder()
            .issuer_name(issuer)
            .not_valid_before(now - timedelta(minutes=10))
            .not_valid_after(now + timedelta(days=2))
        )
        ca = (
            builder.subject_name(issuer)
            .serial_number(x509.random_serial_number())
            .public_key(key.public_key())
            .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
            .add_extension(
                x509.SubjectKeyIdentifier.from_public_key(key.public_key()), critical=False
            )
            .add_extension(
                x509.KeyUsage(True, False, False, False, False, True, True, False, False),
                critical=True,
            )
            .sign(key, hashes.SHA256())
        )
        self.public = root / "ca.pem"
        self.public.write_bytes(ca.public_bytes(serialization.Encoding.PEM))
        self.context = ssl.create_default_context(cafile=str(self.public))

        def leaf(name, names):
            private = ec.generate_private_key(ec.SECP256R1())
            cert = (
                builder.subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, name)]))
                .serial_number(x509.random_serial_number())
                .public_key(private.public_key())
                .add_extension(x509.SubjectAlternativeName(names), critical=False)
                .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
                .add_extension(
                    x509.AuthorityKeyIdentifier.from_issuer_public_key(key.public_key()),
                    critical=False,
                )
                .add_extension(
                    x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), critical=False
                )
                .sign(key, hashes.SHA256())
            )
            secret = root / (name + ".key")
            secret.touch(mode=0o600)
            secret.write_bytes(
                private.private_bytes(
                    serialization.Encoding.PEM,
                    serialization.PrivateFormat.PKCS8,
                    serialization.NoEncryption(),
                )
            )
            public = root / (name + ".pem")
            public.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
            return {"ssl_certificate": str(public), "ssl_key": str(secret)}

        self.config = leaf(
            "ha",
            [
                x509.DNSName("localhost"),
                x509.IPAddress(ip_address("127.0.0.1")),
                x509.IPAddress(ip_address("10.0.2.2")),
            ],
        )
        if fixtures:
            leaf("fixture", [x509.DNSName("apps.view.test")])
