import java.io.BufferedReader;
import java.io.InputStreamReader;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.Arrays;
import java.util.List;
import java.util.regex.Pattern;

/**
 * The iri-obfuscate hashing rule in plain Java (11 or later, no dependencies).
 * Copy the obfuscate method into your own code. See "How the hashes are made" in the README.
 */
public class IriObfuscate {

    private static final String BASE32 = "abcdefghijklmnopqrstuvwxyz234567";
    private static final Pattern ALREADY_HASHED = Pattern.compile("[a-z2-7]{16}");

    /** Returns the hashed IRI, or null when the IRI stays as it is. */
    public static String obfuscate(String iri, List<String> namespaces) {
        // 1. The longest namespace the IRI starts with.
        String namespace = null;
        for (String candidate : namespaces) {
            if (iri.startsWith(candidate) && (namespace == null || candidate.length() > namespace.length())) {
                namespace = candidate;
            }
        }
        if (namespace == null) {
            return null;
        }

        // 2. The rest of the IRI. Empty or already hashed: leave it.
        String rest = iri.substring(namespace.length());
        if (rest.isEmpty() || ALREADY_HASHED.matcher(rest).matches()) {
            return null;
        }

        // 3. Split at the first "/" or "#".
        int cut = firstSeparator(rest);
        String classPart = cut < 0 ? "" : rest.substring(0, cut);
        String idPart = cut < 0 ? rest : rest.substring(cut + 1);

        // 4. SHA-256 of class + zero byte + id, as UTF-8.
        byte[] data = (classPart + "\0" + idPart).getBytes(StandardCharsets.UTF_8);
        byte[] digest = sha256(data);

        // 5. and 6. The first 10 bytes as 16 lowercase base32 characters, after the namespace.
        return namespace + base32(Arrays.copyOf(digest, 10));
    }

    private static int firstSeparator(String rest) {
        int slash = rest.indexOf('/');
        int hash = rest.indexOf('#');
        if (slash < 0) return hash;
        if (hash < 0) return slash;
        return Math.min(slash, hash);
    }

    private static byte[] sha256(byte[] data) {
        try {
            return MessageDigest.getInstance("SHA-256").digest(data);
        } catch (NoSuchAlgorithmException e) {
            throw new IllegalStateException(e);
        }
    }

    /** Base32 (RFC 4648) in lowercase. 10 bytes give exactly 16 characters, so no padding. */
    private static String base32(byte[] bytes) {
        StringBuilder out = new StringBuilder();
        int buffer = 0;
        int bits = 0;
        for (byte b : bytes) {
            buffer = (buffer << 8) | (b & 0xff);
            bits += 8;
            while (bits >= 5) {
                out.append(BASE32.charAt((buffer >> (bits - 5)) & 31));
                bits -= 5;
            }
        }
        return out.toString();
    }

    /** Reads lines of "namespace namespace ...<TAB>iri" and prints the result, or "-" when unchanged. */
    public static void main(String[] args) throws Exception {
        BufferedReader in = new BufferedReader(new InputStreamReader(System.in, StandardCharsets.UTF_8));
        String line;
        while ((line = in.readLine()) != null) {
            String[] parts = line.split("\t", 2);
            String result = obfuscate(parts[1], List.of(parts[0].split(" ")));
            System.out.println(result == null ? "-" : result);
        }
    }
}
