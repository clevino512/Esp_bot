Ci-joint les lien pour télécharger les modèles officiels de whisper tiny/base et médieum

## Models tiny
https://openaipublic.azureedge.net/main/whisper/models/65147644a518d12f04e32d6f3b26facc3f8dd46e5390956a9424a650c0ce22b9/tiny.pt

## models base 
https://openaipublic.azureedge.net/main/whisper/models/ed3a0b6b1c0edf879ad9b11b1af5a0e6ab5db9205f891f668f8b0e6c6326e34e/base.pt

## models medium
https://openaipublic.azureedge.net/main/whisper/models/345ae4da62f9b3d59415adc60127b97c714f32e89e936602e85993674d08dcb1/medium.pt
 
Pour les télecharger voici un script qui télecharge une à la fois : 

mkdir -p models/cache/whisper
cd models/cache/whisper
wget -c --tries=0 --waitretry=10 "[URL_DE_TINY](https://openaipublic.azureedge.net/main/whisper/models/ed3a0b6b1c0edf879ad9b11b1af5a0e6ab5db9205f891f668f8b0e6c6326e34e/base.pt)" // à remplace URL par celui d'en haut 


