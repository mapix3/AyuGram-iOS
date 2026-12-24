import hashlib
import hmac
import secrets
import _ayu
import _ayu_java
import _ayu_jlang
from _ayu_java import JavaObject, register
from _ayu_jlang import GeneralSecurityException, NoSuchAlgorithmException, _source_bytes


def _failures():
    out = {}
    for path, base in (("java.security.InvalidKeyException", GeneralSecurityException), ("java.security.InvalidAlgorithmParameterException", GeneralSecurityException), ("java.security.SignatureException", GeneralSecurityException), ("java.security.KeyStoreException", GeneralSecurityException), ("java.security.UnrecoverableKeyException", GeneralSecurityException), ("java.security.spec.InvalidKeySpecException", GeneralSecurityException), ("javax.crypto.NoSuchPaddingException", GeneralSecurityException), ("javax.crypto.IllegalBlockSizeException", GeneralSecurityException), ("javax.crypto.BadPaddingException", GeneralSecurityException)):
        name = path.rsplit(".", 1)[-1]
        out[name] = type(name, (base,), {"_path": path})
        register({path: out[name]})
    out["AEADBadTagException"] = type("AEADBadTagException", (out["BadPaddingException"],), {"_path": "javax.crypto.AEADBadTagException"})
    register({"javax.crypto.AEADBadTagException": out["AEADBadTagException"]})
    return out


globals().update(_failures())
_TABLES = []


def _tables():
    if _TABLES:
        return _TABLES[0]
    power, log = [0] * 256, [0] * 256
    value = 1
    for index in range(255):
        power[index], log[value] = value, index
        value ^= (value << 1) ^ (0x11b if value & 128 else 0)
        value &= 255
    box, back = [0] * 256, [0] * 256
    for index in range(256):
        inverse = power[(255 - log[index]) % 255] if index else 0
        mixed = inverse
        for shift in range(1, 5):
            mixed ^= (inverse << shift | inverse >> 8 - shift) & 255
        box[index] = mixed ^ 99
        back[mixed ^ 99] = index

    def times(left, right):
        return power[(log[left] + log[right]) % 255] if left and right else 0
    forward = [[] for _ in range(4)]
    reverse = [[] for _ in range(4)]
    for index in range(256):
        value = box[index]
        word = times(value, 2) << 24 | value << 16 | value << 8 | times(value, 3)
        value = back[index]
        other = times(value, 14) << 24 | times(value, 9) << 16 | times(value, 13) << 8 | times(value, 11)
        for turn in range(4):
            forward[turn].append((word >> 8 * turn | word << 32 - 8 * turn) & 0xffffffff)
            reverse[turn].append((other >> 8 * turn | other << 32 - 8 * turn) & 0xffffffff)
    _TABLES.append((box, back, forward, reverse))
    return _TABLES[0]


class AES:
    def __init__(self, key):
        key = bytes(key)
        if len(key) not in (16, 24, 32):
            raise InvalidKeyException("Unsupported key size: " + str(len(key)) + " bytes")
        box, back, forward, reverse = _tables()
        size = len(key) // 4
        self.rounds = size + 6
        words = [int.from_bytes(key[index * 4:index * 4 + 4], "big") for index in range(size)]
        turn = 1
        for index in range(size, 4 * (self.rounds + 1)):
            value = words[-1]
            if index % size == 0:
                value = (value << 8 | value >> 24) & 0xffffffff
            if index % size == 0 or size == 8 and index % size == 4:
                value = box[value >> 24] << 24 | box[value >> 16 & 255] << 16 | box[value >> 8 & 255] << 8 | box[value & 255]
            if index % size == 0:
                value ^= turn << 24
                turn = turn << 1 ^ (0x11b if turn & 128 else 0)
            words.append(words[index - size] ^ value)
        self.keys = words
        first, second, third, fourth = reverse
        self.others = []
        for step in range(self.rounds, -1, -1):
            for value in words[step * 4:step * 4 + 4]:
                self.others.append(value if step in (0, self.rounds) else first[box[value >> 24]] ^ second[box[value >> 16 & 255]] ^ third[box[value >> 8 & 255]] ^ fourth[box[value & 255]])

    def encrypt(self, block):
        box, _, (one, two, three, four), _ = _tables()
        keys = self.keys
        a = int.from_bytes(block[0:4], "big") ^ keys[0]
        b = int.from_bytes(block[4:8], "big") ^ keys[1]
        c = int.from_bytes(block[8:12], "big") ^ keys[2]
        d = int.from_bytes(block[12:16], "big") ^ keys[3]
        at = 4
        for _ in range(self.rounds - 1):
            a, b, c, d = one[a >> 24] ^ two[b >> 16 & 255] ^ three[c >> 8 & 255] ^ four[d & 255] ^ keys[at], one[b >> 24] ^ two[c >> 16 & 255] ^ three[d >> 8 & 255] ^ four[a & 255] ^ keys[at + 1], one[c >> 24] ^ two[d >> 16 & 255] ^ three[a >> 8 & 255] ^ four[b & 255] ^ keys[at + 2], one[d >> 24] ^ two[a >> 16 & 255] ^ three[b >> 8 & 255] ^ four[c & 255] ^ keys[at + 3]
            at += 4
        out = (box[a >> 24] << 24 | box[b >> 16 & 255] << 16 | box[c >> 8 & 255] << 8 | box[d & 255]) ^ keys[at]
        out = out << 32 | (box[b >> 24] << 24 | box[c >> 16 & 255] << 16 | box[d >> 8 & 255] << 8 | box[a & 255]) ^ keys[at + 1]
        out = out << 32 | (box[c >> 24] << 24 | box[d >> 16 & 255] << 16 | box[a >> 8 & 255] << 8 | box[b & 255]) ^ keys[at + 2]
        return (out << 32 | (box[d >> 24] << 24 | box[a >> 16 & 255] << 16 | box[b >> 8 & 255] << 8 | box[c & 255]) ^ keys[at + 3]).to_bytes(16, "big")

    def decrypt(self, block):
        _, back, _, (one, two, three, four) = _tables()
        keys = self.others
        a = int.from_bytes(block[0:4], "big") ^ keys[0]
        b = int.from_bytes(block[4:8], "big") ^ keys[1]
        c = int.from_bytes(block[8:12], "big") ^ keys[2]
        d = int.from_bytes(block[12:16], "big") ^ keys[3]
        at = 4
        for _ in range(self.rounds - 1):
            a, b, c, d = one[a >> 24] ^ two[d >> 16 & 255] ^ three[c >> 8 & 255] ^ four[b & 255] ^ keys[at], one[b >> 24] ^ two[a >> 16 & 255] ^ three[d >> 8 & 255] ^ four[c & 255] ^ keys[at + 1], one[c >> 24] ^ two[b >> 16 & 255] ^ three[a >> 8 & 255] ^ four[d & 255] ^ keys[at + 2], one[d >> 24] ^ two[c >> 16 & 255] ^ three[b >> 8 & 255] ^ four[a & 255] ^ keys[at + 3]
            at += 4
        out = (back[a >> 24] << 24 | back[d >> 16 & 255] << 16 | back[c >> 8 & 255] << 8 | back[b & 255]) ^ keys[at]
        out = out << 32 | (back[b >> 24] << 24 | back[a >> 16 & 255] << 16 | back[d >> 8 & 255] << 8 | back[c & 255]) ^ keys[at + 1]
        out = out << 32 | (back[c >> 24] << 24 | back[b >> 16 & 255] << 16 | back[a >> 8 & 255] << 8 | back[d & 255]) ^ keys[at + 2]
        return (out << 32 | (back[d >> 24] << 24 | back[c >> 16 & 255] << 16 | back[b >> 8 & 255] << 8 | back[a & 255]) ^ keys[at + 3]).to_bytes(16, "big")


def _xor(left, right):
    size = len(left)
    return (int.from_bytes(left, "big") ^ int.from_bytes(right[:size], "big")).to_bytes(size, "big")


def _stream(cipher, counter, data, bits=128):
    mask = (1 << bits) - 1
    value = int.from_bytes(counter, "big")
    fixed = value & ~mask
    encrypt = cipher.encrypt
    blocks = []
    for index in range((len(data) + 15) // 16):
        blocks.append(encrypt((fixed | value + index & mask).to_bytes(16, "big")))
    return _xor(data, b"".join(blocks)) if data else b""


def _authenticate(cipher, counter, extra, data):
    key = int.from_bytes(cipher.encrypt(bytes(16)), "big")
    table = [[0] * 256 for _ in range(16)]
    value = key
    for bit in range(128):
        table[bit // 8][128 >> bit % 8] = value
        value = value >> 1 ^ (0xe1 << 120 if value & 1 else 0)
    for row in table:
        for index in range(1, 256):
            top = 1 << index.bit_length() - 1
            if index != top:
                row[index] = row[top] ^ row[index ^ top]
    total = 0
    blocks = extra + bytes(-len(extra) % 16) + data + bytes(-len(data) % 16) + (len(extra) * 8).to_bytes(8, "big") + (len(data) * 8).to_bytes(8, "big")
    for at in range(0, len(blocks), 16):
        mixed = (total ^ int.from_bytes(blocks[at:at + 16], "big")).to_bytes(16, "big")
        total = 0
        for row, value in zip(table, mixed):
            total ^= row[value]
    return _xor(cipher.encrypt(counter), total.to_bytes(16, "big"))


def aes_crypt(mode, encrypts, key, data, vector=None, padded=False, extra=b"", tag=16, segment=16):
    cipher = AES(key)
    if mode == "GCM":
        if len(vector) == 12:
            counter = vector + b"\0\0\0\1"
        else:
            counter = _hashed(cipher, vector)
        first = (int.from_bytes(counter, "big") & ~0xffffffff | (int.from_bytes(counter[12:], "big") + 1 & 0xffffffff)).to_bytes(16, "big")
        if encrypts:
            out = _stream(cipher, first, data, 32)
            return out + _authenticate(cipher, counter, extra, out)[:tag]
        body, found = data[:len(data) - tag], data[len(data) - tag:]
        if len(data) < tag or not hmac.compare_digest(_authenticate(cipher, counter, extra, body)[:tag], found):
            raise AEADBadTagException("mac check in GCM failed")
        return _stream(cipher, first, body, 32)
    if mode == "CTR":
        return _stream(cipher, vector, data)
    out = []
    if mode in ("CFB", "OFB"):
        state = vector
        for at in range(0, len(data), segment):
            chunk = data[at:at + segment]
            mask = cipher.encrypt(state)
            piece = _xor(chunk, mask)
            out.append(piece)
            fed = mask if mode == "OFB" else (piece if encrypts else chunk)
            state = (state + fed[:segment])[-16:]
        return b"".join(out)
    if encrypts and padded:
        rest = 16 - len(data) % 16
        data += bytes([rest]) * rest
    if len(data) % 16:
        raise IllegalBlockSizeException("the data is not a multiple of the block length")
    chain = vector
    step = cipher.encrypt if encrypts else cipher.decrypt
    for at in range(0, len(data), 16):
        block = data[at:at + 16]
        if mode == "CBC":
            if encrypts:
                chain = step(_xor(block, chain))
                out.append(chain)
            else:
                out.append(_xor(step(block), chain))
                chain = block
        else:
            out.append(step(block))
    text = b"".join(out)
    if not encrypts and padded:
        rest = text[-1] if text else 0
        if not 1 <= rest <= 16 or text[-rest:] != bytes([rest]) * rest:
            raise BadPaddingException("pad block corrupted")
        text = text[:-rest]
    return text


def _hashed(cipher, vector):
    padded = vector + bytes(-len(vector) % 16)
    key = int.from_bytes(cipher.encrypt(bytes(16)), "big")
    total = 0
    for at in range(0, len(padded) + 16, 16):
        block = padded[at:at + 16] if at < len(padded) else bytes(8) + (len(vector) * 8).to_bytes(8, "big")
        left = total ^ int.from_bytes(block, "big")
        total, value = 0, key
        for bit in range(127, -1, -1):
            if left >> bit & 1:
                total ^= value
            value = value >> 1 ^ (0xe1 << 120 if value & 1 else 0)
    return total.to_bytes(16, "big")


def _der(tag, *parts):
    body = b"".join(parts)
    size = len(body)
    if size < 128:
        return bytes([tag, size]) + body
    length = size.to_bytes((size.bit_length() + 7) // 8, "big")
    return bytes([tag, 128 | len(length)]) + length + body


def _der_int(value):
    return _der(2, value.to_bytes(value.bit_length() // 8 + 1, "big"))


def _der_read(data, at=0):
    try:
        tag, size = data[at], data[at + 1]
        at += 2
        if size & 128:
            count = size & 127
            size = int.from_bytes(data[at:at + count], "big")
            at += count
        if at + size > len(data):
            raise InvalidKeySpecException("the key is cut off")
        return tag, data[at:at + size], at + size
    except IndexError:
        raise InvalidKeySpecException("the key is cut off")


def _der_items(data):
    out = []
    at = 0
    while at < len(data):
        tag, body, at = _der_read(data, at)
        out.append((tag, body))
    return out


def _der_inside(data, tag=0x30):
    found, body, _ = _der_read(data)
    if found != tag:
        raise InvalidKeySpecException("unexpected key format")
    return _der_items(body)


def _number(item):
    return int.from_bytes(item[1], "big")


_RSA = _der(0x30, bytes.fromhex("06092a864886f70d010101"), b"\5\0")
_CURVE = bytes.fromhex("06082a8648ce3d030107")
_ELLIPTIC = _der(0x30, bytes.fromhex("06072a8648ce3d0201"), _CURVE)
_P = 0xffffffff00000001000000000000000000000000ffffffffffffffffffffffff
_N = 0xffffffff00000000ffffffffffffffffbce6faada7179e84f3b9cac2fc632551
_B = 0x5ac635d8aa3a93e7b3ebbd55769886bc651d06b0cc53b0f63bce3c3e27d2604b
_G = (0x6b17d1f2e12c4247f8bce6e563a440f277037d812deb33a0f4a13945d898c296, 0x4fe342e2fe1a7f9b8ee7eb4a7c0f9e162bce33576b315ececbb6406837bf51f5)


def _add(left, right):
    x1, y1, z1 = left
    x2, y2, z2 = right
    if not z1:
        return right
    if not z2:
        return left
    a, b = z1 * z1 % _P, z2 * z2 % _P
    u1, u2 = x1 * b % _P, x2 * a % _P
    s1, s2 = y1 * b * z2 % _P, y2 * a * z1 % _P
    if u1 == u2:
        return _double(left) if s1 == s2 else (1, 1, 0)
    h, r = u2 - u1, s2 - s1
    square = h * h % _P
    cube = h * square % _P
    v = u1 * square % _P
    x = (r * r - cube - 2 * v) % _P
    return x, (r * (v - x) - s1 * cube) % _P, h * z1 * z2 % _P


def _double(point):
    x, y, z = point
    if not z or not y:
        return 1, 1, 0
    square = y * y % _P
    s = 4 * x * square % _P
    fourth = z * z % _P
    m = 3 * (x - fourth) * (x + fourth) % _P
    out = (m * m - 2 * s) % _P
    return out, (m * (s - out) - 8 * square * square) % _P, 2 * y * z % _P


def _multiply(point, count):
    total, step = (1, 1, 0), (point[0], point[1], 1)
    while count:
        if count & 1:
            total = _add(total, step)
        step = _double(step)
        count >>= 1
    if not total[2]:
        return None
    inverse = pow(total[2], -1, _P)
    return total[0] * inverse * inverse % _P, total[1] * inverse * inverse * inverse % _P


class Key(JavaObject):
    _path = "java.security.Key"

    def __init__(self, data=b"", algorithm="AES", kind="RAW"):
        self.data = bytes(data)
        self.algorithm = str(algorithm)
        self.kind = kind

    def getEncoded(self):
        return self.data

    def getAlgorithm(self):
        return self.algorithm

    def getFormat(self):
        return self.kind

    def equals(self, other):
        return isinstance(other, Key) and hmac.compare_digest(self.data, other.data)

    def isDestroyed(self):
        return False


class SecretKeySpec(Key):
    _path = "javax.crypto.spec.SecretKeySpec"

    def __init__(self, data, *args):
        data = _source_bytes(data)
        if len(args) == 3:
            data = data[int(args[0]):int(args[0]) + int(args[1])]
        if not data:
            raise _ayu_jlang.IllegalArgumentException("Empty key")
        super().__init__(data, args[-1] if args else "AES")


class IvParameterSpec(JavaObject):
    _path = "javax.crypto.spec.IvParameterSpec"
    bits = 128

    def __init__(self, data, offset=0, count=None):
        data = _source_bytes(data)
        self.data = data[int(offset):] if count is None else data[int(offset):int(offset) + int(count)]

    def getIV(self):
        return self.data

    def getParameterSpec(self, *args):
        return self


class GCMParameterSpec(IvParameterSpec):
    _path = "javax.crypto.spec.GCMParameterSpec"

    def __init__(self, bits, data, *args):
        super().__init__(data, *args)
        self.bits = int(bits)

    def getTLen(self):
        return self.bits


class MGF1ParameterSpec(JavaObject):
    _path = "java.security.spec.MGF1ParameterSpec"

    def __init__(self, name):
        self.name = str(name)

    def getDigestAlgorithm(self):
        return self.name


for _name in ("1", "224", "256", "384", "512"):
    setattr(MGF1ParameterSpec, "SHA" + _name, MGF1ParameterSpec("SHA-" + _name))


class OAEPParameterSpec(JavaObject):
    _path = "javax.crypto.spec.OAEPParameterSpec"

    def __init__(self, digest, name, mask, *args):
        self.digest, self.mask = _digest_name(digest), _digest_name(mask.name)


class PBEKeySpec(JavaObject):
    _path = "javax.crypto.spec.PBEKeySpec"

    def __init__(self, password, salt=b"", iterations=1000, bits=256):
        self.password = password if isinstance(password, str) else "".join(item if isinstance(item, str) else chr(item) for item in password or ())
        self.salt = _source_bytes(salt)
        self.iterations = int(iterations)
        self.bits = int(bits)

    def clearPassword(self):
        self.password = ""


class EncodedKeySpec(JavaObject):
    _path = "java.security.spec.EncodedKeySpec"

    def __init__(self, data):
        self.data = _source_bytes(data)

    def getEncoded(self):
        return self.data


class RSAKey(Key):
    _path = "java.security.interfaces.RSAKey"

    def __init__(self, modulus, exponent, private=None, primes=None):
        self.modulus, self.exponent, self.private, self.primes = modulus, exponent, private, primes
        self.size = (modulus.bit_length() + 7) // 8
        inner = _der(0x30, _der_int(modulus), _der_int(exponent))
        if private is None:
            data = _der(0x30, _RSA, _der(3, b"\0", inner))
        else:
            p, q = primes or (0, 0)
            rest = (private % (p - 1), private % (q - 1), pow(q, -1, p)) if primes else (0, 0, 0)
            inner = _der(0x30, _der_int(0), *[_der_int(value) for value in (modulus, exponent, private, p, q) + rest])
            data = _der(0x30, _der_int(0), _RSA, _der(4, inner))
        super().__init__(data, "RSA", "X.509" if private is None else "PKCS#8")

    def getModulus(self):
        return _ayu_java.phantom("java.math.BigInteger")(self.modulus)

    def getPublicExponent(self):
        return _ayu_java.phantom("java.math.BigInteger")(self.exponent)

    def getPrivateExponent(self):
        return _ayu_java.phantom("java.math.BigInteger")(self.private or 0)

    def public(self, value):
        return pow(value, self.exponent, self.modulus)

    def secret(self, value):
        if self.private is None:
            raise InvalidKeyException("a private key is required")
        if not self.primes:
            return pow(value, self.private, self.modulus)
        p, q = self.primes
        left, right = pow(value, self.private % (p - 1), p), pow(value, self.private % (q - 1), q)
        return right + q * ((left - right) * pow(q, -1, p) % p)


class ECKey(Key):
    _path = "java.security.interfaces.ECKey"

    def __init__(self, point, private=None):
        self.point, self.private = point, private
        packed = b"\4" + point[0].to_bytes(32, "big") + point[1].to_bytes(32, "big")
        if private is None:
            data = _der(0x30, _ELLIPTIC, _der(3, b"\0", packed))
        else:
            data = _der(0x30, _der_int(0), _ELLIPTIC, _der(4, _der(0x30, _der_int(1), _der(4, private.to_bytes(32, "big")), _der(0xa1, _der(3, b"\0", packed)))))
        super().__init__(data, "EC", "X.509" if private is None else "PKCS#8")


def _public(data):
    algorithm, packed = _der_inside(data)[:2]
    kind = _der_items(algorithm[1])
    if _der(6, kind[0][1]) == _RSA[2:13]:
        modulus, exponent = _der_inside(packed[1][1:])[:2]
        return RSAKey(_number(modulus), _number(exponent))
    if len(kind) > 1 and _der(6, kind[1][1]) == _CURVE and len(packed[1]) == 66 and packed[1][1] == 4:
        x, y = int.from_bytes(packed[1][2:34], "big"), int.from_bytes(packed[1][34:], "big")
        if (y * y - x * x * x + 3 * x - _B) % _P:
            raise InvalidKeySpecException("the point is not on the curve")
        return ECKey((x, y))
    raise InvalidKeySpecException("unsupported key")


def _private(data):
    _, algorithm, packed = _der_inside(data)[:3]
    kind = _der_items(algorithm[1])
    inner = _der_inside(packed[1])
    if _der(6, kind[0][1]) == _RSA[2:13]:
        values = [_number(item) for item in inner[1:6]]
        return RSAKey(values[0], values[1], values[2], (values[3], values[4]) if values[3] else None)
    if len(kind) > 1 and _der(6, kind[1][1]) == _CURVE:
        secret = _number(inner[1])
        return ECKey(_multiply(_G, secret), secret)
    raise InvalidKeySpecException("unsupported key")


class KeyFactory(JavaObject):
    _path = "java.security.KeyFactory"

    @staticmethod
    def getInstance(name, *args):
        if str(name).upper() not in ("RSA", "EC"):
            raise NoSuchAlgorithmException(str(name) + " KeyFactory not available")
        return KeyFactory()

    def generatePublic(self, spec):
        return RSAKey(int(spec.modulus), int(spec.exponent)) if isinstance(spec, RSASpec) else _public(spec.data)

    def generatePrivate(self, spec):
        return _private(spec.data)


class RSASpec(JavaObject):
    _path = "java.security.spec.RSAPublicKeySpec"

    def __init__(self, modulus, exponent):
        self.modulus, self.exponent = modulus, exponent


class KeyPair(JavaObject):
    _path = "java.security.KeyPair"

    def __init__(self, public, private):
        self.public, self.private = public, private

    def getPublic(self):
        return self.public

    def getPrivate(self):
        return self.private


class KeyPairGenerator(JavaObject):
    _path = "java.security.KeyPairGenerator"

    def __init__(self, name):
        self.name = name
        self.bits = 2048

    @staticmethod
    def getInstance(name, *args):
        if str(name).upper() not in ("RSA", "EC"):
            raise NoSuchAlgorithmException(str(name) + " KeyPairGenerator not available")
        return KeyPairGenerator(str(name).upper())

    def initialize(self, value, *args):
        if isinstance(value, int):
            self.bits = value
        elif self.name == "RSA":
            self.bits = int(value.getKeysize())
        elif self.name == "EC" and str(getattr(value, "name", "secp256r1")).lower() not in ("secp256r1", "prime256v1", "p-256"):
            raise InvalidAlgorithmParameterException("only secp256r1 is supported")

    def generateKeyPair(self):
        if self.name == "EC":
            secret = secrets.randbelow(_N - 1) + 1
            point = _multiply(_G, secret)
            return KeyPair(ECKey(point), ECKey(point, secret))
        prime = _ayu_java.phantom("java.math.BigInteger").probablePrime
        while True:
            p, q = prime(self.bits - self.bits // 2).value, prime(self.bits // 2).value
            whole = (p - 1) * (q - 1)
            if p != q and (p * q).bit_length() == self.bits and whole % 65537:
                break
        private = pow(65537, -1, whole)
        return KeyPair(RSAKey(p * q, 65537), RSAKey(p * q, 65537, private, (p, q)))

    genKeyPair = generateKeyPair


class ECGenParameterSpec(JavaObject):
    _path = "java.security.spec.ECGenParameterSpec"

    def __init__(self, name):
        self.name = str(name)

    def getName(self):
        return self.name


def _digest_name(name):
    text = str(name).lower().replace("-", "").replace("/", "_")
    text = {"sha": "sha1", "sha512_256": "sha512_256"}.get(text, text)
    if text.startswith("sha3") and not text.startswith("sha3_") and text != "sha384":
        text = "sha3_" + text[4:]
    try:
        hashlib.new(text)
    except ValueError:
        raise NoSuchAlgorithmException(str(name) + " not available")
    return text


_PREFIXES = {"md5": "3020300c06082a864886f70d020505000410", "sha1": "3021300906052b0e03021a05000414", "sha224": "302d300d06096086480165030402040500041c", "sha256": "3031300d060960864801650304020105000420", "sha384": "3041300d060960864801650304020205000430", "sha512": "3051300d060960864801650304020305000440"}


class Signature(JavaObject):
    _path = "java.security.Signature"

    def __init__(self, digest, kind):
        self.digest, self.kind = digest, kind
        self.key = None
        self.data = bytearray()

    @staticmethod
    def getInstance(name, *args):
        digest, _, kind = str(name).upper().partition("WITH")
        if kind not in ("RSA", "ECDSA"):
            raise NoSuchAlgorithmException(str(name) + " Signature not available")
        return Signature(_digest_name(digest), kind)

    def initSign(self, key, *args):
        self.key = key
        self.data = bytearray()

    initVerify = initSign

    def update(self, data, offset=0, count=None):
        chunk = bytes([data & 255]) if isinstance(data, int) else _source_bytes(data)
        self.data.extend(chunk[int(offset):] if count is None else chunk[int(offset):int(offset) + int(count)])

    def _padded(self):
        body = bytes.fromhex(_PREFIXES[self.digest]) + hashlib.new(self.digest, self.data).digest()
        return b"\0\1" + b"\xff" * (self.key.size - len(body) - 3) + b"\0" + body

    def _short(self):
        found = hashlib.new(self.digest, self.data).digest()[:32]
        return int.from_bytes(found, "big")

    def sign(self):
        if self.key is None or self.key.private is None:
            raise InvalidKeyException("a private key is required")
        if self.kind == "RSA":
            out = self.key.secret(int.from_bytes(self._padded(), "big")).to_bytes(self.key.size, "big")
        else:
            while True:
                nonce = secrets.randbelow(_N - 1) + 1
                r = _multiply(_G, nonce)[0] % _N
                s = pow(nonce, -1, _N) * (self._short() + r * self.key.private) % _N
                if r and s:
                    break
            out = _der(0x30, _der_int(r), _der_int(s))
        self.data = bytearray()
        return out

    def verify(self, signature):
        signature = _source_bytes(signature)
        try:
            if self.kind == "RSA":
                return len(signature) == self.key.size and hmac.compare_digest(self.key.public(int.from_bytes(signature, "big")).to_bytes(self.key.size, "big"), self._padded())
            r, s = [_number(item) for item in _der_inside(signature)[:2]]
            if not 0 < r < _N or not 0 < s < _N:
                return False
            inverse = pow(s, -1, _N)
            left = _multiply(_G, self._short() * inverse % _N) or (0, 0)
            right = _multiply(self.key.point, r * inverse % _N) or (0, 0)
            total = _add(left + (1 if left != (0, 0) else 0,), right + (1 if right != (0, 0) else 0,))
            return bool(total[2]) and total[0] * pow(total[2], -2, _P) % _P % _N == r
        except InvalidKeySpecException as error:
            raise SignatureException(str(error))
        finally:
            self.data = bytearray()


class KeyAgreement(JavaObject):
    _path = "javax.crypto.KeyAgreement"

    @staticmethod
    def getInstance(name, *args):
        if str(name).upper() != "ECDH":
            raise NoSuchAlgorithmException(str(name) + " KeyAgreement not available")
        return KeyAgreement()

    def init(self, key, *args):
        self.key = key

    def doPhase(self, key, last=True):
        self.shared = _multiply(key.point, self.key.private)[0].to_bytes(32, "big")

    def generateSecret(self, name=None):
        return self.shared if name is None else Key(self.shared, name)


class Mac(JavaObject):
    _path = "javax.crypto.Mac"

    def __init__(self, name):
        self.name = str(name)
        self.digest = _digest_name(self.name.lower().replace("hmac", "", 1).replace("with", ""))
        self.key = b""

    @staticmethod
    def getInstance(name, *args):
        if not str(name).lower().startswith("hmac"):
            raise NoSuchAlgorithmException(str(name) + " Mac not available")
        return Mac(name)

    def init(self, key, *args):
        self.key = key.getEncoded()
        self.reset()

    def reset(self):
        self.value = hmac.new(self.key, digestmod=self.digest)

    def update(self, data, offset=0, count=None):
        chunk = bytes([data & 255]) if isinstance(data, int) else _source_bytes(data)
        self.value.update(chunk[int(offset):] if count is None else chunk[int(offset):int(offset) + int(count)])

    def doFinal(self, data=None):
        if data is not None:
            self.update(data)
        out = self.value.digest()
        self.reset()
        return out

    def getMacLength(self):
        return hashlib.new(self.digest).digest_size

    def getAlgorithm(self):
        return self.name


class KeyGenerator(JavaObject):
    _path = "javax.crypto.KeyGenerator"

    def __init__(self, name):
        self.name = name
        self.bits = 256
        self.alias = None

    @staticmethod
    def getInstance(name, *args):
        return KeyGenerator(str(name))

    def init(self, value, *args):
        if isinstance(value, int):
            self.bits = value
        elif isinstance(value, KeyGenParameterSpec):
            self.bits, self.alias = value.bits, value.alias

    def generateKey(self):
        key = Key(secrets.token_bytes(self.bits // 8), self.name)
        if self.alias is not None:
            KeyStore.getInstance().setEntry(self.alias, key)
        return key


class SecretKeyFactory(JavaObject):
    _path = "javax.crypto.SecretKeyFactory"

    def __init__(self, name):
        self.name = name
        digest = str(name).upper().partition("HMAC")[2] or "SHA1"
        self.digest = _digest_name(digest.replace("AND8BIT", ""))

    @staticmethod
    def getInstance(name, *args):
        if not str(name).upper().startswith("PBKDF2"):
            raise NoSuchAlgorithmException(str(name) + " SecretKeyFactory not available")
        return SecretKeyFactory(name)

    def generateSecret(self, spec):
        if not spec.salt or spec.iterations < 1 or spec.bits < 8:
            raise InvalidKeySpecException("wrong key parameters")
        return Key(hashlib.pbkdf2_hmac(self.digest, spec.password.encode("utf-8"), spec.salt, spec.iterations, spec.bits // 8), self.name)


class KeyGenParameterSpec(JavaObject):
    _path = "android.security.keystore.KeyGenParameterSpec"

    def __init__(self, alias, bits):
        self.alias, self.bits = alias, bits

    class Builder(JavaObject):
        _path = "android.security.keystore.KeyGenParameterSpec.Builder"

        def __init__(self, alias, *args):
            self.alias = str(alias)
            self.bits = 256

        def setKeySize(self, bits):
            self.bits = int(bits)
            return self

        def _skip(self, *args):
            return self

        setBlockModes = setEncryptionPaddings = setDigests = setUserAuthenticationRequired = setRandomizedEncryptionRequired = setSignaturePaddings = setUserAuthenticationValidityDurationSeconds = setInvalidatedByBiometricEnrollment = setUnlockedDeviceRequired = setIsStrongBoxBacked = _skip

        def build(self):
            return KeyGenParameterSpec(self.alias, self.bits)


class KeyStore(JavaObject):
    _path = "java.security.KeyStore"
    _prefix = "ayu.keystore."

    class SecretKeyEntry(JavaObject):
        _path = "java.security.KeyStore.SecretKeyEntry"

        def __init__(self, key):
            self.key = key

        def getSecretKey(self):
            return self.key

    @staticmethod
    def getInstance(*args):
        return KeyStore()

    @staticmethod
    def getDefaultType():
        return "AndroidKeyStore"

    def load(self, *args):
        pass

    def setEntry(self, alias, entry, *args):
        key = entry.key if isinstance(entry, KeyStore.SecretKeyEntry) else entry
        _ayu.call("kv.set", self._prefix + str(alias), key.getAlgorithm() + ":" + key.getEncoded().hex())

    def getKey(self, alias, *args):
        found = _ayu.call("kv.get", self._prefix + str(alias))
        if not found:
            return None
        algorithm, _, text = str(found).partition(":")
        return Key(bytes.fromhex(text), algorithm)

    def getEntry(self, alias, *args):
        key = self.getKey(alias)
        return None if key is None else KeyStore.SecretKeyEntry(key)

    def containsAlias(self, alias):
        return self.getKey(alias) is not None

    isKeyEntry = containsAlias

    def deleteEntry(self, alias):
        _ayu.call("kv.remove", self._prefix + str(alias))

    def aliases(self):
        names = _ayu.call("kv.keys", self._prefix) or []
        return _ayu_java.phantom("java.util.Enumeration")([str(name)[len(self._prefix):] for name in names if str(name).startswith(self._prefix)])

    def size(self):
        return len(self.aliases().values)


def _mask(seed, size, digest):
    out = b""
    count = 0
    while len(out) < size:
        out += hashlib.new(digest, seed + count.to_bytes(4, "big")).digest()
        count += 1
    return out[:size]


class Cipher(JavaObject):
    _path = "javax.crypto.Cipher"
    ENCRYPT_MODE, DECRYPT_MODE, WRAP_MODE, UNWRAP_MODE = 1, 2, 3, 4
    PUBLIC_KEY, PRIVATE_KEY, SECRET_KEY = 1, 2, 3

    def __init__(self, name):
        parts = str(name).split("/")
        self.name = str(name)
        self.kind = parts[0].upper()
        self.mode = parts[1].upper() if len(parts) > 1 else "ECB"
        self.padding = parts[2].upper() if len(parts) > 2 else ("PKCS1PADDING" if self.kind == "RSA" else "PKCS5PADDING")
        base = self.mode.rstrip("0123456789")
        if self.kind.startswith("AES") and len(self.kind) > 3:
            self.kind = "AES"
        if self.kind not in ("AES", "RSA") or self.kind == "AES" and base not in ("ECB", "CBC", "CTR", "GCM", "CFB", "OFB"):
            raise NoSuchAlgorithmException("Cannot find any provider supporting " + self.name)
        if self.kind == "AES" and self.padding not in ("NOPADDING", "PKCS5PADDING", "PKCS7PADDING"):
            raise NoSuchPaddingException(self.padding)
        self.segment = 1 if self.mode in ("CFB8", "OFB8") else 16
        self.mode = base
        self.vector = None
        self.reset()

    @staticmethod
    def getInstance(name, *args):
        return Cipher(name)

    @staticmethod
    def getMaxAllowedKeyLength(*args):
        return 2147483647

    def reset(self):
        self.data = bytearray()
        self.extra = bytearray()

    def init(self, mode, key, spec=None, *args):
        self.isEncrypting = int(mode) in (1, 3)
        self.key = key
        self.oaep = spec if isinstance(spec, OAEPParameterSpec) else None
        self.reset()
        if self.kind == "RSA" or self.mode == "ECB":
            return
        size = 12 if self.mode == "GCM" else 16
        if isinstance(spec, IvParameterSpec):
            self.vector, self.tag = spec.data, spec.bits // 8
        elif self.isEncrypting:
            self.vector, self.tag = secrets.token_bytes(size), 16
        else:
            raise InvalidAlgorithmParameterException("no IV set when one expected")
        if self.mode != "GCM" and len(self.vector) != 16 or not self.vector:
            raise InvalidAlgorithmParameterException("expected IV length of 16 but was " + str(len(self.vector)))
        AES(key.getEncoded())

    def getIV(self):
        return self.vector

    def getParameters(self):
        return GCMParameterSpec(self.tag * 8, self.vector) if self.mode == "GCM" else IvParameterSpec(self.vector or b"")

    def getBlockSize(self):
        return 16 if self.kind == "AES" else 0

    def getAlgorithm(self):
        return self.name

    def getOutputSize(self, count):
        return (int(count) // 16 + 1) * 16 if self.mode != "GCM" else int(count) + 16

    def updateAAD(self, data, *args):
        self.extra.extend(_source_bytes(data))

    def update(self, data, offset=0, count=None):
        data = _source_bytes(data)
        self.data.extend(data[int(offset):] if count is None else data[int(offset):int(offset) + int(count)])
        return b""

    def _asymmetric(self, data):
        size = self.key.size
        oaep = self.padding.startswith("OAEP")
        digest = self.oaep.digest if self.oaep is not None else (_digest_name(self.padding[8:].partition("AND")[0]) if self.padding.startswith("OAEPWITH") else "sha1")
        inner = self.oaep.mask if self.oaep is not None else "sha1"
        width = hashlib.new(digest).digest_size
        room = size if self.padding == "NOPADDING" else size - (2 * width + 2 if oaep else 11)
        if self.isEncrypting:
            if len(data) > room:
                raise IllegalBlockSizeException("the data is longer than " + str(room) + " bytes")
            if oaep:
                seed = secrets.token_bytes(width)
                body = hashlib.new(digest, b"").digest() + bytes(room - len(data)) + b"\1" + data
                body = _xor(body, _mask(seed, len(body), inner))
                block = b"\0" + _xor(seed, _mask(body, width, inner)) + body
            elif self.padding == "NOPADDING":
                block = data
            elif self.key.private is not None:
                block = b"\0\1" + b"\xff" * (size - len(data) - 3) + b"\0" + data
            else:
                block = b"\0\2" + bytes(secrets.randbelow(255) + 1 for _ in range(size - len(data) - 3)) + b"\0" + data
            number = int.from_bytes(block, "big")
            return (self.key.secret(number) if self.key.private is not None else self.key.public(number)).to_bytes(size, "big")
        number = int.from_bytes(data, "big")
        block = (self.key.secret(number) if self.key.private is not None else self.key.public(number)).to_bytes(size, "big")
        if self.padding == "NOPADDING":
            return block
        if oaep:
            seed, body = block[1:1 + width], block[1 + width:]
            seed = _xor(seed, _mask(body, width, inner))
            body = _xor(body, _mask(seed, len(body), inner))
            at = body.find(b"\1", width)
            if block[0] or body[:width] != hashlib.new(digest, b"").digest() or at == -1 or any(body[width:at]):
                raise BadPaddingException("OAEP decoding failed")
            return body[at + 1:]
        at = block.find(b"\0", 2)
        if block[0] or block[1] not in (1, 2) or at < 10:
            raise BadPaddingException("RSA decoding failed")
        return block[at + 1:]

    def doFinal(self, data=None, offset=0, count=None):
        if data is not None:
            self.update(data, offset, count)
        whole = bytes(self.data)
        extra = bytes(self.extra)
        self.reset()
        if self.kind == "RSA":
            return self._asymmetric(whole)
        return aes_crypt(self.mode, self.isEncrypting, self.key.getEncoded(), whole, self.vector, self.padding != "NOPADDING", extra, getattr(self, "tag", 16), self.segment)

    def wrap(self, key):
        return self.doFinal(key.getEncoded())

    def unwrap(self, data, name, kind=3):
        found = self.doFinal(data)
        return Key(found, name) if int(kind) == 3 else (_public(found) if int(kind) == 1 else _private(found))


class CipherInputStream(_ayu_jlang.InputStream):
    _path = "javax.crypto.CipherInputStream"

    def __init__(self, source, cipher):
        super().__init__(cipher.doFinal(_source_bytes(source)))


class CipherOutputStream(_ayu_jlang.OutputStream):
    _path = "javax.crypto.CipherOutputStream"

    def __init__(self, target, cipher):
        super().__init__(target)
        self.cipher = cipher
        self.isFinished = False

    def flush(self):
        pass

    def close(self):
        if not self.isFinished:
            self.isFinished = True
            self.data = bytearray(self.cipher.doFinal(bytes(self.data)))
            super().flush()
        self.target.close()


for _class in (Key, SecretKeySpec, IvParameterSpec, GCMParameterSpec, MGF1ParameterSpec, OAEPParameterSpec, PBEKeySpec, EncodedKeySpec, RSAKey, ECKey, KeyFactory, RSASpec, KeyPair, KeyPairGenerator, ECGenParameterSpec, Signature, KeyAgreement, Mac, KeyGenerator, SecretKeyFactory, KeyGenParameterSpec, KeyGenParameterSpec.Builder, KeyStore, KeyStore.SecretKeyEntry, Cipher, CipherInputStream, CipherOutputStream):
    register({_class._path: _class})

register({
    "javax.crypto.SecretKey": Key,
    "java.security.PublicKey": Key,
    "java.security.PrivateKey": Key,
    "java.security.interfaces.RSAPublicKey": RSAKey,
    "java.security.interfaces.RSAPrivateKey": RSAKey,
    "java.security.interfaces.ECPublicKey": ECKey,
    "java.security.interfaces.ECPrivateKey": ECKey,
    "java.security.spec.X509EncodedKeySpec": EncodedKeySpec,
    "java.security.spec.PKCS8EncodedKeySpec": EncodedKeySpec
})
