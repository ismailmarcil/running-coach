import sys

from garmin_fit_sdk import Decoder, Stream

messages, errors = Decoder(Stream.from_file(sys.argv[1])).read()
print("Erreurs :", errors)

unknown = [k for k in messages if not str(k).endswith("_mesgs")]
print("Clés des messages inconnus :", unknown)

msg_233 = messages.get(233) or messages.get("233") or []
for m in msg_233[:5]:
    print(m)
