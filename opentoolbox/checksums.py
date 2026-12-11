"""Empreintes SHA-256 de tout ce qu'OpenToolbox peut télécharger, à des adresses figées (révision précise, jamais
une branche qui bouge). Un fichier dont l'empreinte diffère est refusé et supprimé. Généré, puis relu."""

# Dossiers des composants intégrés à la version compilée (à côté de l'exécutable, ou Contents/Resources sous macOS) :
# inventoriés par packaging/release_files.py, réutilisés tels quels par une mise à jour légère.
COMPONENT_DIRS = ("bin", "lib", "libreoffice", "models", "tessdata")

MIRROR = "https://github.com/RAMEENZ/OpenToolbox/releases/download/composants/"


def mirror_url(url: str, sha256: str) -> str:
    """Copie de secours d'un fichier de cette table (release « composants » du dépôt, .github/workflows/mirror.yml)."""
    return MIRROR + f"{sha256[:16]}-{url.rstrip('/').rsplit('/', 1)[-1]}"


TESSDATA_COMMIT = "87416418657359cb625c412a48b6e1d6d41c29bd"
TESSERACT_COMMIT = "ab058d3919ba69074853afb4479a004bc1fc58cb"
HF_REVISIONS = {
    "LaMa-ONNX": "c3c0c9e468934d62e79c329e35d82dd09ff8c444",
    "Qwen2.5-0.5B-Instruct-ct2-int8": "4c6321ff9d93b9c0d838e4cfa1397eb75cea5ceb",
    "Qwen2.5-1.5B-Instruct-ct2-int8": "55bb006d27f0b32c8b872a49fecc1d27b5071276",
    "Real-ESRGAN-onnx": "7eb61ffa15128a442d62da8c4842864202a22286",
    "sherpa-onnx-whisper-base": "bb53ee204431c90d314c1cc08d28d23e5b7927cc",
    "sherpa-onnx-whisper-small": "8f3c18b358db4d1f2fc1eae49d75cd20989e4309",
    "sherpa-onnx-whisper-tiny": "65176e2deb88badc814a94058666cadccc29b61c",
    "sherpa-onnx-whisper-turbo": "2ca6ff69fc878651b770880507669577ac41c2ff",
}

SHA256 = {
    "https://github.com/BtbN/FFmpeg-Builds/releases/download/autobuild-2026-11-30-12-45/"
    "ffmpeg-n8.1.3-1018-g945159fc5b-win64-gpl-shared-8.1.zip":
        "c857d67074b27ebbe31f22aaffea840dbf471d199c141b7fa89f1f18c28c4022",
    "https://github.com/BtbN/FFmpeg-Builds/releases/download/autobuild-2026-11-30-12-45/"
    "ffmpeg-n8.1.3-1018-g945159fc5b-linux64-gpl-shared-8.1.tar.xz":
        "e74164b65c9ea1487ace76af2c1ff7b3b1476bd4d62bd584b0fd986e0a8f3222",
    "https://ffmpeg.martin-riedl.de/download/macos/arm64/1795207104_9.1/ffmpeg.zip":
        "1f66e9a690a7f1c9e60b012379f8869c11818d1797f45b21dbb2f2564ba61ae1",
    "https://ffmpeg.martin-riedl.de/download/macos/arm64/1795207104_9.1/ffprobe.zip":
        "6ef2df5f575042923a28537ab37adf936f28bf3e7b85de23a1447ed447ec1dbd",
    "https://github.com/ip7z/7zip/releases/download/26.06/7z2606-mac.tar.xz":
        "b6f17920b4240940461dac8ef4009891881ac44d2a5ead625ede2ec8472185dd",
    "https://download.documentfoundation.org/libreoffice/stable/26.8.3/mac/aarch64/LibreOffice_26.8.3_MacOS_aarch64.dmg":
        "66524a2350123ab7dfd48c76be86f3e8e371fb2e2acb606cd0e734e9aa455454",
    "https://download.documentfoundation.org/libreoffice/stable/26.8.3/deb/x86_64/LibreOffice_26.8.3_Linux_x86-64_deb.tar.gz":
        "e7cd3538e85818ff9dd9bb65386769fde927011242aace5a144989f4000dcabf",
    "https://argos-net.com/v1/translate-de_en-1_3.argosmodel":
        "becc2b0011f8249fcb89be9ecb75ba0d876b1fab93c28ee6ff0420936897d637",
    "https://argos-net.com/v1/translate-en_de-1_3.argosmodel":
        "6cd847f0c06c9c66013e6b0932e07fd54a6d90894659c02bf6c5247b72fb25b1",
    "https://argos-net.com/v1/translate-en_es-1_0.argosmodel":
        "d698d0ef87ad70d5d184b7fa6965905bf4368f09a2bb9ffb165a79bac96af0c4",
    "https://argos-net.com/v1/translate-en_fr-1_9.argosmodel":
        "3a65ed83364f4e7b06e30f9dd823db1934899ed3ce839e63f46dc7b09dc797b4",
    "https://argos-net.com/v1/translate-en_it-1_0.argosmodel":
        "dde2180001a47904ecbbd688a41e35db8a040e4fd5b52e4f29b4bb499516ab32",
    "https://argos-net.com/v1/translate-en_nl-1_8.argosmodel":
        "91406f040619fb519e16af9c304709e9f3195297e626eec6924d62c7c981a33b",
    "https://argos-net.com/v1/translate-en_pt-1_9.argosmodel":
        "0c5350a2fa5b923de1346edc0d42e08e38bab2e33cede3a0b9a48eb4281ad8a9",
    "https://argos-net.com/v1/translate-es_en-1_9.argosmodel":
        "c54df2b62fceaf54a3ce5d97db6bf56efd7940063329f6778f4212d2acb370d4",
    "https://argos-net.com/v1/translate-fr_en-1_9.argosmodel":
        "3b3052fee6bb1e8e8e632a26a723eb2a2c7710dfe73ba61ffd9b83e85d4f14c1",
    "https://argos-net.com/v1/translate-it_en-1_0.argosmodel":
        "d2dd23b8b702f612b8127f07c7a0391f5f2a8b93344e6ddc9dd93c81824e85cb",
    "https://argos-net.com/v1/translate-nl_en-1_8.argosmodel":
        "f49ac90c5812e0cb86a2858f4cfa61accec8709612728e6f805f0771c9a91e0e",
    "https://argos-net.com/v1/translate-pt_en-1_9.argosmodel":
        "ae76df6f650895c16f2b582065014fab496755ca846ecb19fae81d51f332a38e",
    "https://download.documentfoundation.org/libreoffice/stable/26.8.3/win/x86_64/LibreOffice_26.8.3_Win_x86-64.msi":
        "0e6918c273eabbdbbd800ee0dacbbf130a14c13c2e4cec861b06dd59e015bf94",
    "https://github.com/TRvlvr/model_repo/releases/download/all_public_uvr_models/Kim_Vocal_2.onnx":
        "ce74ef3b6a6024ce44211a07be9cf8bc6d87728cc852a68ab34eb8e58cde9c8b",
    "https://github.com/danielgatis/rembg/releases/download/v0.0.0/isnet-general-use.onnx":
        "60920e99c45464f2ba57bee2ad08c919a52bbf852739e96947fbb4358c0d964a",
    "https://github.com/danielgatis/rembg/releases/download/v0.0.0/silueta.onnx":
        "75da6c8d2f8096ec743d071951be73b4a8bc7b3e51d9a6625d63644f90ffeedb",
    "https://github.com/ip7z/7zip/releases/download/26.06/7z2606-linux-x64.tar.xz":
        "2b539cf067b2ad48e1baa5093dbaa8818b73542d1222a0ffde9dc5f2922ea62e",
    "https://github.com/ip7z/7zip/releases/download/26.06/7z2606-x64.exe":
        "9b697f65ecc2d9b0152f5ee96d72dde522a7827690349d9307935dacf40f42ec",
    "https://github.com/ip7z/7zip/releases/download/26.06/7zr.exe":
        "e80db2dad715a6c5adabe292d31ed54e11f4e9b99ca349827b50573b175891bc",
    "https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/silero_vad.onnx":
        "9e2449e1087496d8d4caba907f23e0bd3f78d91fa552479bb9c23ac09cbb1fd6",
    "https://huggingface.co/Carve/LaMa-ONNX/resolve/c3c0c9e468934d62e79c329e35d82dd09ff8c444/lama.onnx":
        "351e481e287f345b7fbfd026068cfb9ec0c7f24b440e6501458ebe54a833d1a1",
    "https://huggingface.co/Carve/LaMa-ONNX/resolve/c3c0c9e468934d62e79c329e35d82dd09ff8c444/lama_fp32.onnx":
        "1faef5301d78db7dda502fe59966957ec4b79dd64e16f03ed96913c7a4eb68d6",
    "https://huggingface.co/csukuangfj/sherpa-onnx-whisper-base/resolve/bb53ee204431c90d314c1cc08d28d23e5b7927cc/base-decoder.int8.onnx":
        "9759d217388a01b3a4c7c15533201067b48ae819c4daafc8624e64b9409dc02d",
    "https://huggingface.co/csukuangfj/sherpa-onnx-whisper-base/resolve/bb53ee204431c90d314c1cc08d28d23e5b7927cc/base-decoder.onnx":
        "8a12c3f6ad65bb5b86d7e6eccc302378f20f9fb2df6cb10747c62895da7ac194",
    "https://huggingface.co/csukuangfj/sherpa-onnx-whisper-base/resolve/bb53ee204431c90d314c1cc08d28d23e5b7927cc/base-encoder.int8.onnx":
        "0b8fb1304b6109976038efff5ace81720e00386f3ff6b54ee8c75291ca0a1e11",
    "https://huggingface.co/csukuangfj/sherpa-onnx-whisper-base/resolve/bb53ee204431c90d314c1cc08d28d23e5b7927cc/base-encoder.onnx":
        "5a6b87cb313993f6c9fefec9e7027556f6cb30becddf49655bee36c50ecc12d7",
    "https://huggingface.co/csukuangfj/sherpa-onnx-whisper-base/resolve/bb53ee204431c90d314c1cc08d28d23e5b7927cc/base-tokens.txt":
        "b34b360dbb493e781e479794586d661700670d65564001f23024971d1f2fa126",
    "https://huggingface.co/csukuangfj/sherpa-onnx-whisper-small/resolve/8f3c18b358db4d1f2fc1eae49d75cd20989e4309/small-decoder.int8.onnx":
        "acad50b5c782696e91b55914cc5ab4f756f1532f76e22aa6fc615f39fb69a8ee",
    "https://huggingface.co/csukuangfj/sherpa-onnx-whisper-small/resolve/8f3c18b358db4d1f2fc1eae49d75cd20989e4309/small-decoder.onnx":
        "a4165cca5c77e381938c0e111032a384901b1e434ae2ad948859035392d21d2c",
    "https://huggingface.co/csukuangfj/sherpa-onnx-whisper-small/resolve/8f3c18b358db4d1f2fc1eae49d75cd20989e4309/small-encoder.int8.onnx":
        "4cbe7b22fa9026b843b60a68640c747de05bafb1a11b57edc0e66c232d9f33a9",
    "https://huggingface.co/csukuangfj/sherpa-onnx-whisper-small/resolve/8f3c18b358db4d1f2fc1eae49d75cd20989e4309/small-encoder.onnx":
        "119bd1e8ba0524baee1687f6b22bf0abd2fe539549cd000734edbca81c66751e",
    "https://huggingface.co/csukuangfj/sherpa-onnx-whisper-small/resolve/8f3c18b358db4d1f2fc1eae49d75cd20989e4309/small-tokens.txt":
        "b34b360dbb493e781e479794586d661700670d65564001f23024971d1f2fa126",
    "https://huggingface.co/csukuangfj/sherpa-onnx-whisper-tiny/resolve/65176e2deb88badc814a94058666cadccc29b61c/tiny-decoder.int8.onnx":
        "d2fece8dd42771f1df975c6c0445770d0c292bf7547c2cae04a6c0cc57540925",
    "https://huggingface.co/csukuangfj/sherpa-onnx-whisper-tiny/resolve/65176e2deb88badc814a94058666cadccc29b61c/tiny-decoder.onnx":
        "e144c07dc6b55cece24392811f2d934b97013811f5e677d1315d341a0a74a25d",
    "https://huggingface.co/csukuangfj/sherpa-onnx-whisper-tiny/resolve/65176e2deb88badc814a94058666cadccc29b61c/tiny-encoder.int8.onnx":
        "d24fb083ae3b1041fc24e97971d60e280c9342201fbb67b0ab428a8b4a51a434",
    "https://huggingface.co/csukuangfj/sherpa-onnx-whisper-tiny/resolve/65176e2deb88badc814a94058666cadccc29b61c/tiny-encoder.onnx":
        "42c1d4cbf889632ba21ab6f0d4064c80209755f265ce5cd630db4a6793e7089c",
    "https://huggingface.co/csukuangfj/sherpa-onnx-whisper-tiny/resolve/65176e2deb88badc814a94058666cadccc29b61c/tiny-tokens.txt":
        "b34b360dbb493e781e479794586d661700670d65564001f23024971d1f2fa126",
    "https://huggingface.co/csukuangfj/sherpa-onnx-whisper-turbo/resolve/2ca6ff69fc878651b770880507669577ac41c2ff/turbo-decoder.int8.onnx":
        "20accd02388482eb3a46bd615631adfdc85e1eb2c7db9ea3f02a40ffe6b81547",
    "https://huggingface.co/csukuangfj/sherpa-onnx-whisper-turbo/resolve/2ca6ff69fc878651b770880507669577ac41c2ff/turbo-decoder.onnx":
        "b24db5d90fa230c5eaa6b823d74862ced9e0d1dc3e01ec46601968e8db0e09ec",
    "https://huggingface.co/csukuangfj/sherpa-onnx-whisper-turbo/resolve/2ca6ff69fc878651b770880507669577ac41c2ff/turbo-encoder.int8.onnx":
        "b02dcdf54f348741e93fe732b67d933c8dcb6735655f710640143081db38878b",
    "https://huggingface.co/csukuangfj/sherpa-onnx-whisper-turbo/resolve/2ca6ff69fc878651b770880507669577ac41c2ff/turbo-encoder.onnx":
        "1b960f278564fb8bbacd544d4f85f4dd6d8a64d3aa89543d8f2c4021c926f976",
    "https://huggingface.co/csukuangfj/sherpa-onnx-whisper-turbo/resolve/2ca6ff69fc878651b770880507669577ac41c2ff/turbo-tokens.txt":
        "b34b360dbb493e781e479794586d661700670d65564001f23024971d1f2fa126",
    "https://huggingface.co/jncraton/Qwen2.5-0.5B-Instruct-ct2-int8/resolve/4c6321ff9d93b9c0d838e4cfa1397eb75cea5ceb/config.json":
        "3361b85af004d8990d67a351aded9c60c3ef30bcd386a809b0c1dd80f93198ef",
    "https://huggingface.co/jncraton/Qwen2.5-0.5B-Instruct-ct2-int8/resolve/4c6321ff9d93b9c0d838e4cfa1397eb75cea5ceb/generation_config.json":
        "e558847a8b4402616f1273797b015104dc266fe4b520056fca88823ba8f8ebe6",
    "https://huggingface.co/jncraton/Qwen2.5-0.5B-Instruct-ct2-int8/resolve/4c6321ff9d93b9c0d838e4cfa1397eb75cea5ceb/model.bin":
        "b6d8dda7a5dffe272726b782102f3181c409d049e014e809d80363578be921fc",
    "https://huggingface.co/jncraton/Qwen2.5-0.5B-Instruct-ct2-int8/resolve/4c6321ff9d93b9c0d838e4cfa1397eb75cea5ceb/tokenizer.json":
        "c0382117ea329cdf097041132f6d735924b697924d6f6fc3945713e96ce87539",
    "https://huggingface.co/jncraton/Qwen2.5-0.5B-Instruct-ct2-int8/resolve/4c6321ff9d93b9c0d838e4cfa1397eb75cea5ceb/tokenizer_config.json":
        "5b5d4f65d0acd3b2d56a35b56d374a36cbc1c8fa5cf3b3febbbfabf22f359583",
    "https://huggingface.co/jncraton/Qwen2.5-0.5B-Instruct-ct2-int8/resolve/4c6321ff9d93b9c0d838e4cfa1397eb75cea5ceb/vocabulary.json":
        "86d80735045c11810faacc209414fa28d8f2cc16ba00efccf83bc65820a0e27b",
    "https://huggingface.co/jncraton/Qwen2.5-1.5B-Instruct-ct2-int8/resolve/55bb006d27f0b32c8b872a49fecc1d27b5071276/config.json":
        "3361b85af004d8990d67a351aded9c60c3ef30bcd386a809b0c1dd80f93198ef",
    "https://huggingface.co/jncraton/Qwen2.5-1.5B-Instruct-ct2-int8/resolve/55bb006d27f0b32c8b872a49fecc1d27b5071276/generation_config.json":
        "e558847a8b4402616f1273797b015104dc266fe4b520056fca88823ba8f8ebe6",
    "https://huggingface.co/jncraton/Qwen2.5-1.5B-Instruct-ct2-int8/resolve/55bb006d27f0b32c8b872a49fecc1d27b5071276/model.bin":
        "b04ba4563ce464a32e3a8804aa838d87cb97c081a297e5c818572b67590b6dd2",
    "https://huggingface.co/jncraton/Qwen2.5-1.5B-Instruct-ct2-int8/resolve/55bb006d27f0b32c8b872a49fecc1d27b5071276/tokenizer.json":
        "c0382117ea329cdf097041132f6d735924b697924d6f6fc3945713e96ce87539",
    "https://huggingface.co/jncraton/Qwen2.5-1.5B-Instruct-ct2-int8/resolve/55bb006d27f0b32c8b872a49fecc1d27b5071276/tokenizer_config.json":
        "5b5d4f65d0acd3b2d56a35b56d374a36cbc1c8fa5cf3b3febbbfabf22f359583",
    "https://huggingface.co/jncraton/Qwen2.5-1.5B-Instruct-ct2-int8/resolve/55bb006d27f0b32c8b872a49fecc1d27b5071276/vocabulary.json":
        "86d80735045c11810faacc209414fa28d8f2cc16ba00efccf83bc65820a0e27b",
    "https://huggingface.co/julienkay/Real-ESRGAN-onnx/resolve/7eb61ffa15128a442d62da8c4842864202a22286/onnx/RealESRGAN_x4plus.onnx":
        "249541812cd304f157c230e5019e2710c3ae91204e7f5bb292cd792b4a44cd0d",
    "https://huggingface.co/julienkay/Real-ESRGAN-onnx/resolve/7eb61ffa15128a442d62da8c4842864202a22286/onnx/RealESRGAN_x4plus_anime_6B.onnx":
        "d1b82f791f80a05168f8a9a3b3ae36d6093772ee332f751bb98c99ae69c5d7cc",
    "https://huggingface.co/julienkay/Real-ESRGAN-onnx/resolve/7eb61ffa15128a442d62da8c4842864202a22286/onnx/realesr-general-x4v3.onnx":
        "2320f29a244ab02758a81283d627d9d86f4f7621da18f3ff51f48ceff4856a8a",
    "https://qaihub-public-assets.s3.us-west-2.amazonaws.com/qai-hub-models/models/ddcolor/releases/v0.68.0/ddcolor-onnx-float.zip":
        "06ab462799d8b572ce8888a45d8e7145383c28c493a61e3ef550fb266bd518f9",
    "https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/87416418657359cb625c412a48b6e1d6d41c29bd/afr.traineddata":
        "126d480bfae95be2a911ed4916465e27bde75fea2da631e21b96762e5f239646",
    "https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/87416418657359cb625c412a48b6e1d6d41c29bd/ara.traineddata":
        "e3206d3dc87fd50c24a0fb9f01838615911d25168f4e64415244b67d2bb3e729",
    "https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/87416418657359cb625c412a48b6e1d6d41c29bd/cat.traineddata":
        "250db73cd5b380d2798581295dc12f20d0828cdb335a65d833d12dfdbf57117d",
    "https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/87416418657359cb625c412a48b6e1d6d41c29bd/ces.traineddata":
        "934bcaf97ef3348413263331131c9fa7f55f30db333c711929c124fb635f7e1b",
    "https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/87416418657359cb625c412a48b6e1d6d41c29bd/chi_sim.traineddata":
        "a5fcb6f0db1e1d6d8522f39db4e848f05984669172e584e8d76b6b3141e1f730",
    "https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/87416418657359cb625c412a48b6e1d6d41c29bd/chi_tra.traineddata":
        "529c5b5797d64b126065cd55f2bb4c7fd7b15790798091b1ff259941a829330b",
    "https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/87416418657359cb625c412a48b6e1d6d41c29bd/dan.traineddata":
        "acb1fd074487a31d1294fcdfd7d7c673467ffd8aeacb2ccd61ebcbf04eb4e2fa",
    "https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/87416418657359cb625c412a48b6e1d6d41c29bd/deu.traineddata":
        "19d219bbb6672c869d20a9636c6816a81eb9a71796cb93ebe0cb1530e2cdb22d",
    "https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/87416418657359cb625c412a48b6e1d6d41c29bd/ell.traineddata":
        "4fba8a0b461038d51f1c20d043d4f2ac38c4e778f1b90830847f7bd8fa3ba726",
    "https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/87416418657359cb625c412a48b6e1d6d41c29bd/eng.traineddata":
        "7d4322bd2a7749724879683fc3912cb542f19906c83bcc1a52132556427170b2",
    "https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/87416418657359cb625c412a48b6e1d6d41c29bd/fin.traineddata":
        "61a04cd62b507c3d9ae0e1cda399e6715ebf49dea9df47897c8acdcd3bd3e13c",
    "https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/87416418657359cb625c412a48b6e1d6d41c29bd/fra.traineddata":
        "ced037562e8c80c13122dece28dd477d399af80911a28791a66a63ac1e3445ca",
    "https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/87416418657359cb625c412a48b6e1d6d41c29bd/heb.traineddata":
        "11f9e43ab227f786352a50f75c94c2e9906f1baba86d93276da19da7ce0904db",
    "https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/87416418657359cb625c412a48b6e1d6d41c29bd/hin.traineddata":
        "4c73ffc59d497c186b19d1e90f5d721d678ea6b2e277b719bee4e2af12271825",
    "https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/87416418657359cb625c412a48b6e1d6d41c29bd/ita.traineddata":
        "b8f89e1e785118dac4d51ae042c029a64edb5c3ee42ef73027a6d412748d8827",
    "https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/87416418657359cb625c412a48b6e1d6d41c29bd/jpn.traineddata":
        "1f5de9236d2e85f5fdf4b3c500f2d4926f8d9449f28f5394472d9e8d83b91b4d",
    "https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/87416418657359cb625c412a48b6e1d6d41c29bd/kor.traineddata":
        "6b85e11d9bbf07863b97b3523b1b112844c43e713df8b66418a081fd1060b3b2",
    "https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/87416418657359cb625c412a48b6e1d6d41c29bd/nld.traineddata":
        "ced0e5e046a84c908a6aa7accbef9a232c4a5d9a8276691b81c6ee64d02963f6",
    "https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/87416418657359cb625c412a48b6e1d6d41c29bd/nor.traineddata":
        "0451eb4f8049ae78196806bf878a389a2f40f1386fe038568cf4441226ba6ef2",
    "https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/87416418657359cb625c412a48b6e1d6d41c29bd/pol.traineddata":
        "c4476cdbc0e33d898d32345122b7be1cbf85ace15f920f06c7714756e1ef79b2",
    "https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/87416418657359cb625c412a48b6e1d6d41c29bd/por.traineddata":
        "c4932b937207a9514b7514d518b931a99938c02a28a5a5a553f8599ed58b7deb",
    "https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/87416418657359cb625c412a48b6e1d6d41c29bd/ron.traineddata":
        "9adfde6b51ba4b97efd10ea37c3070fd3fc2bad7815e81f5c3c198cd96216cc9",
    "https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/87416418657359cb625c412a48b6e1d6d41c29bd/rus.traineddata":
        "e16e5e036cce1d9ec2b00063cf8b54472625b9e14d893a169e2b0dedeb4df225",
    "https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/87416418657359cb625c412a48b6e1d6d41c29bd/spa.traineddata":
        "6f2e04d02774a18f01bed44b1111f2cd7f3ba7ac9dc4373cd3f898a40ea6b464",
    "https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/87416418657359cb625c412a48b6e1d6d41c29bd/swe.traineddata":
        "f7304988d41f833efebcc2d529df54b1903ecebbc3da1faabd19a0fddd4fe586",
    "https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/87416418657359cb625c412a48b6e1d6d41c29bd/tur.traineddata":
        "7393381111e1152420fc4092cb44eef4237580d21b92bf30d7d221aad192c6b7",
    "https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/87416418657359cb625c412a48b6e1d6d41c29bd/ukr.traineddata":
        "d59e53e2bded32f4445f124b4b00240fcac7e8044c003ab822ccb94f0b3db59b",
    "https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/87416418657359cb625c412a48b6e1d6d41c29bd/vie.traineddata":
        "79df64caf7bcfb2a27df5042ecb6121e196eada34da774956995747636d5bfa1",
    "https://raw.githubusercontent.com/tesseract-ocr/tesseract/ab058d3919ba69074853afb4479a004bc1fc58cb/tessdata/pdf.ttf":
        "c7845420925a23d88ed830a63957b8af85a66a8daf8d9fc90e843673b2ef1a59",
}
