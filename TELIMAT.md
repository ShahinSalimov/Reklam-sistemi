# Reklam Studio: istifadə təlimatı

## A. Bir dəfəlik quraşdırma (sistemin sahibi edir)
1. cloud.oracle.com/free ünvanında qeydiyyat (bank kartı yoxlama üçün istənilir).
2. Compute > Instances > Create instance: Ubuntu 24.04, VM.Standard.A1.Flex, 2 OCPU, 12 GB, Public IPv4, disk 100 GB.
3. Advanced options > Management > Cloud-init script: deploy/cloud-init.sh mətnini yapışdırın, yalnız PASSWORD sətrini doldurun (ən azı 10 simvol).
4. Subnet > Security List > Add Ingress Rules: 0.0.0.0/0, TCP 80,443.
5. 10-15 dəqiqə sonra https://IP-tire-ilə.sslip.io ünvanını açın (1.2.3.4 -> https://1-2-3-4.sslip.io).

## B. Telefona qurmaq (hər istifadəçi)
Sizə göndərilən linki açın və yuxarıdakı "Quraşdır" düyməsinə toxunun. Başqa heç nə lazım deyil.

Sistemin sahibi linki belə hazırlayır: https://ÜNVAN/?key=PAROL (parolda yalnız hərf, rəqəm və tire olsun).
Bu linkə sahib olan hər kəs sistemə girə bilər, ona görə onu yalnız etibar etdiyiniz adama göndərin.
iPhone-da ikon ilk açılanda parol bir dəfə soruşula bilər.

## C. Gündəlik iş
1. Müştərilər: ad, deyiliş formaları, loqo (bir dəfə).
2. Açar sözlər: məsələn "bank kartları, банковские карты" və kart şəkli (bir dəfə).
3. Sifarişlər: ad, qiymət, təhvil və paylaşım tarixi.
4. Yeni video: videonu seçin, müştəri, format, danışıq dili; "Yüklə və hazırla".
5. Yoxlayın: sözlərə toxunub düzəldin, şəkil əlavə edin, vaxtı 0.2 s çəkin.
6. İstəsəniz: öz səsiniz (MP3), fon musiqisi və səs səviyyəsi, son yazı.
7. "Hazır videonu yarat". Sonra "Telefona saxla / paylaş".

## Problem olsa
- Ünvan açılmır: 4-cü addımdakı portları yoxlayın, 15 dəqiqə gözləyin.
- Serverdə qeyd faylı: /var/log/reklam-setup.log
- Yeniləmə: cd /opt/studio && git pull && docker build -t studio . ; sonra konteyneri yenidən yaradın (data qalır).

## Pulsuz variant: GitHub Codespaces (sınaq üçün)
1. Telefonda Chrome ilə repository-ni açın, "Code" > "Codespaces" > "..." > "New with options", Machine type: 4-core, "Create codespace".
2. İlk dəfə 5-10 dəqiqə gözləyin. DEVET-LINKI.txt faylı açılacaq: içindəki link sistemə girişdir.
3. "Ports" bölməsində 8000 portunun "Visibility" dəyəri "Public" olmalıdır (deyilsə, əl ilə dəyişin).
4. İşi bitirəndə github.com/codespaces səhifəsində "Stop codespace" edin, yoxsa pulsuz saatlar xərclənir.
5. Növbəti dəfə həmin codespace-i açın: link dəyişmir.

Limit: ayda 120 core-saat (4-core maşında 30 saat). 30 dəqiqə istifadə olunmasa, dayanır və link işləmir.
