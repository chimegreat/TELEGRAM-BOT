from Crypto.Cipher import AES
from Crypto.Util.Padding import pad, unpad
import base64

class EncryptionHelper:
    @staticmethod
    def encrypt(key: str, iv: str, value: str) -> str:
        """
        Encrypt a plaintext string using AES/CBC/PKCS5Padding and return Base64 encoded result.
        """
        try:
            # Convert key and IV to bytes
            key_bytes = key.encode('utf-8')
            iv_bytes = iv.encode('utf-8')

            # Create cipher
            cipher = AES.new(key_bytes, AES.MODE_CBC, iv_bytes)

            # PKCS5 padding
            padded_data = pad(value.encode('utf-8'), AES.block_size)

            # Encrypt and Base64 encode
            encrypted_bytes = cipher.encrypt(padded_data)
            encrypted_base64 = base64.b64encode(encrypted_bytes).decode('utf-8')

            return encrypted_base64
        except Exception as ex:
            print("Encryption error:", str(ex))
            return None

    @staticmethod
    def decrypt(key: str, iv: str, encrypted_value: str) -> str:
        """
        Decrypt a Base64 encoded AES/CBC/PKCS5Padding string back to plaintext.
        """
        try:
            # Convert key and IV to bytes
            key_bytes = key.encode('utf-8')
            iv_bytes = iv.encode('utf-8')

            # Create cipher
            cipher = AES.new(key_bytes, AES.MODE_CBC, iv_bytes)

            # Base64 decode and decrypt
            encrypted_bytes = base64.b64decode(encrypted_value)
            decrypted_bytes = unpad(cipher.decrypt(encrypted_bytes), AES.block_size)

            return decrypted_bytes.decode('utf-8')
        except Exception as ex:
            print("Decryption error:", str(ex))
            return None
