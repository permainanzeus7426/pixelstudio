# Pixel Studio

Animasi pixel-art vertikal berdurasi tepat 90 detik, berisi enam fakta
kucing dengan narasi pria berbahasa Indonesia yang santai. Si oren berjalan
bolak-balik, berganti sudut pandang, dan menjelajahi jalanan, gedung, rumah,
atap, serta pohon.

## Membuat video

Pasang dependensi Python:

```bash
python3 -m pip install -r requirements.txt
```

Jalankan generator dengan koneksi internet untuk membuat narasi:

```bash
python3 buat_animasi.py
```

Video MP4 akan disimpan sebagai `fakta-kucing-pixel.mp4` (720 × 1280,
24 fps, durasi 1 menit 30 detik). Lokasi keluaran dapat diubah dengan
`--output`, misalnya `python3 buat_animasi.py --output /tmp/kucing.mp4`.

## Membuat video dengan ElevenLabs di GitHub

1. Pastikan API key disimpan sebagai secret bernama `ELEVENLABS_API_KEY`.
2. Buka tab **Actions**, pilih **Render video dengan ElevenLabs**, lalu klik
   **Run workflow**.
3. Setelah selesai, buka hasil workflow dan unduh artifact
   `fakta-kucing-pixel`.

Edge TTS tetap menjadi pilihan default jika script dijalankan tanpa
`--tts elevenlabs`.
