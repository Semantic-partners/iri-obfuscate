"""The Java and C# examples give the same results as test-vectors.yml.

Skipped when Java or .NET is not available. GitHub's ubuntu runners have both.
Without a local dotnet, the C# test uses the mcr.microsoft.com/dotnet/sdk:8.0
Docker image, but only if it has already been pulled.
"""

import shutil
import subprocess

import pytest

from conftest import REPO_ROOT, load_vectors

VECTORS = load_vectors()
HASHING = REPO_ROOT / "examples" / "hashing"
DOTNET_IMAGE = "mcr.microsoft.com/dotnet/sdk:8.0"


def vector_input() -> str:
    return "".join(" ".join(c["prefixes"]) + "\t" + c["input"] + "\n" for c in VECTORS)


def expected() -> list[str]:
    return [c["output"] or "-" for c in VECTORS]


def run(cmd: list[str], **kwargs) -> list[str]:
    result = subprocess.run(cmd, input=vector_input().encode("utf-8"), capture_output=True, timeout=300, **kwargs)
    assert result.returncode == 0, result.stderr.decode()
    return result.stdout.decode("utf-8").splitlines()


@pytest.mark.skipif(shutil.which("java") is None, reason="java not installed")
def test_java_example():
    assert run(["java", str(HASHING / "java" / "IriObfuscate.java")]) == expected()


def _dotnet_image_present() -> bool:
    if shutil.which("docker") is None:
        return False
    return subprocess.run(["docker", "image", "inspect", DOTNET_IMAGE], capture_output=True).returncode == 0


@pytest.mark.skipif(
    shutil.which("dotnet") is None and not _dotnet_image_present(),
    reason="dotnet not installed and no local .NET SDK image",
)
def test_csharp_example(tmp_path):
    for f in (HASHING / "dotnet").iterdir():
        shutil.copy(f, tmp_path)
    if shutil.which("dotnet"):
        cmd = ["dotnet", "run", "--project", str(tmp_path), "-v", "q"]
    else:
        cmd = ["docker", "run", "--rm", "-i", "-v", f"{tmp_path}:/src", "-w", "/src", DOTNET_IMAGE, "dotnet", "run", "-v", "q"]
    assert run(cmd) == expected()
