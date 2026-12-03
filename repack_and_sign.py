import glob
import os
import shutil
import subprocess
import zipfile


def find_build_tool(name: str, env: dict) -> str:
    found = shutil.which(name, path=env.get("PATH"))
    if found:
        return found
    sdk_root = (
        env.get("ANDROID_HOME")
        or env.get("ANDROID_SDK_ROOT")
        or os.path.expanduser("~/AppData/Local/Android/Sdk" if os.name == "nt" else "~/Android/Sdk")
    )
    patterns = [
        os.path.join(sdk_root, "build-tools", "*", name),
        os.path.join(sdk_root, "build-tools", "*", f"{name}.exe"),
        os.path.join(sdk_root, "build-tools", "*", f"{name}.bat"),
    ]
    matches = []
    for pat in patterns:
        matches.extend(glob.glob(pat))
    if matches:
        return sorted(matches)[-1]
    raise FileNotFoundError(f"Could not locate '{name}'. Set ANDROID_HOME or add build-tools to PATH.")


def repack_and_sign():
    base_dir = os.path.dirname(os.path.abspath(__file__))
    extracted_dir = os.path.join(base_dir, "extracted")
    if not os.path.isdir(extracted_dir) or not os.listdir(extracted_dir):
        raise FileNotFoundError(f"Missing or empty extracted APK directory: {extracted_dir}")

    unaligned_apk = os.path.join(base_dir, "base_shop_unaligned.apk")
    aligned_apk = os.path.join(base_dir, "base_shop_aligned.apk")
    final_apk = os.path.join(base_dir, "base_shop_patched.apk")

    custom_env = os.environ.copy()
    if custom_env.get("JAVA_HOME"):
        java_bin = os.path.join(custom_env["JAVA_HOME"], "bin")
        custom_env["PATH"] = java_bin + os.pathsep + custom_env.get("PATH", "")

    # 1. Zip extracted directory into unaligned_apk
    print("Packing files into APK archive...")
    if os.path.exists(unaligned_apk):
        os.remove(unaligned_apk)

    with zipfile.ZipFile(unaligned_apk, "w", zipfile.ZIP_DEFLATED) as zip_out:
        for root, _dirs, files in os.walk(extracted_dir):
            for file in files:
                full_path = os.path.join(root, file)
                rel_path = os.path.relpath(full_path, extracted_dir).replace("\\", "/")

                if rel_path.startswith("META-INF/") and (
                    rel_path.endswith(".SF") or rel_path.endswith(".RSA") or rel_path.endswith(".DSA")
                ):
                    continue

                if file.endswith(".so") or file == "resources.arsc" or rel_path.startswith("assets/bin/Data/"):
                    zip_out.write(full_path, rel_path, compress_type=zipfile.ZIP_STORED)
                else:
                    zip_out.write(full_path, rel_path, compress_type=zipfile.ZIP_DEFLATED)

    print(f"-> Unaligned APK created: {os.path.getsize(unaligned_apk)} bytes")

    # 2. Zipalign
    print("Running zipalign...")
    zipalign_tool = find_build_tool("zipalign", custom_env)
    if os.path.exists(aligned_apk):
        os.remove(aligned_apk)

    cmd_zipalign = [zipalign_tool, "-p", "-f", "4", unaligned_apk, aligned_apk]
    res = subprocess.run(cmd_zipalign, capture_output=True, text=True, env=custom_env)
    if res.returncode != 0:
        print("Zipalign failed:", res.stderr)
        return False
    print(f"-> Zipaligned APK created: {os.path.getsize(aligned_apk)} bytes")

    # 3. Sign with debug.keystore
    print("Signing APK with debug keystore...")
    apksigner_tool = find_build_tool("apksigner", custom_env)
    keystore_path = os.environ.get("MW_KEYSTORE", os.path.expanduser("~/.android/debug.keystore"))
    if not os.path.exists(keystore_path):
        raise FileNotFoundError(f"Keystore not found: {keystore_path}. Set MW_KEYSTORE to override.")

    if os.path.exists(final_apk):
        os.remove(final_apk)
    shutil.copy(aligned_apk, final_apk)

    cmd_sign = [
        apksigner_tool, "sign",
        "--ks", keystore_path,
        "--ks-pass", "pass:android",
        "--key-pass", "pass:android",
        final_apk,
    ]
    res_sign = subprocess.run(cmd_sign, capture_output=True, text=True, env=custom_env)
    if res_sign.returncode != 0:
        print("Apksigner failed:", res_sign.stderr, res_sign.stdout)
        return False
    print("-> APK signed successfully!")

    # 4. Verify APK signature
    cmd_verify = [apksigner_tool, "verify", "-v", final_apk]
    res_verify = subprocess.run(cmd_verify, capture_output=True, text=True, env=custom_env)
    if res_verify.returncode == 0:
        print("-> APK signature verification PASSED!")
        return final_apk
    else:
        print("Signature verification failed:", res_verify.stderr)
        return False


if __name__ == "__main__":
    repack_and_sign()
