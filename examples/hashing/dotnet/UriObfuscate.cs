using System.Security.Cryptography;
using System.Text;
using System.Text.RegularExpressions;

/// <summary>
/// The uri-obfuscate hashing rule in plain C# (.NET 8 or later, no packages).
/// Copy the Obfuscate method into your own code. See "How the hashes are made" in the README.
/// </summary>
public static class UriObfuscate
{
    private const string Base32 = "abcdefghijklmnopqrstuvwxyz234567";
    private static readonly Regex AlreadyHashed = new("^[a-z2-7]{16}\\z");

    /// <summary>Returns the hashed IRI, or null when the IRI stays as it is.</summary>
    public static string? Obfuscate(string iri, IEnumerable<string> namespaces)
    {
        // 1. The longest namespace the IRI starts with.
        string? ns = namespaces
            .Where(candidate => iri.StartsWith(candidate, StringComparison.Ordinal))
            .OrderByDescending(candidate => candidate.Length)
            .FirstOrDefault();
        if (ns is null)
        {
            return null;
        }

        // 2. The rest of the IRI. Empty or already hashed: leave it.
        string rest = iri[ns.Length..];
        if (rest.Length == 0 || AlreadyHashed.IsMatch(rest))
        {
            return null;
        }

        // 3. Split at the first "/" or "#".
        int cut = rest.IndexOfAny(['/', '#']);
        string classPart = cut < 0 ? "" : rest[..cut];
        string idPart = cut < 0 ? rest : rest[(cut + 1)..];

        // 4. SHA-256 of class + zero byte + id, as UTF-8.
        byte[] data = Encoding.UTF8.GetBytes(classPart + "\0" + idPart);
        byte[] digest = SHA256.HashData(data);

        // 5. and 6. The first 10 bytes as 16 lowercase base32 characters, after the namespace.
        return ns + ToBase32(digest[..10]);
    }

    /// <summary>Base32 (RFC 4648) in lowercase. 10 bytes give exactly 16 characters, so no padding.</summary>
    private static string ToBase32(byte[] bytes)
    {
        var output = new StringBuilder();
        int buffer = 0;
        int bits = 0;
        foreach (byte b in bytes)
        {
            buffer = (buffer << 8) | b;
            bits += 8;
            while (bits >= 5)
            {
                output.Append(Base32[(buffer >> (bits - 5)) & 31]);
                bits -= 5;
            }
        }
        return output.ToString();
    }

    /// <summary>Reads lines of "namespace namespace ...&lt;TAB&gt;iri" and prints the result, or "-" when unchanged.</summary>
    public static void Main()
    {
        using var input = new StreamReader(Console.OpenStandardInput(), Encoding.UTF8);
        string? line;
        while ((line = input.ReadLine()) is not null)
        {
            string[] parts = line.Split('\t', 2);
            Console.WriteLine(Obfuscate(parts[1], parts[0].Split(' ')) ?? "-");
        }
    }
}
