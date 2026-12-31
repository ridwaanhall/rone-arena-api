# Ketentuan Layanan API yang Di-hosting

Ini adalah ketentuan layanan untuk memanggil API yang di-hosting di `arena.rone.dev` dan
host keduanya, `arena.fastapicloud.dev`, yang menjalankan kode yang sama. Ketentuan ini
terpisah dari lisensi kode sumber di [LICENSE](LICENSE), yang mengatur kodenya, bukan
layanannya.

Ketentuan untuk seluruh situs ada di <https://rone.dev/id/terms>, termasuk tanggung jawab,
hukum yang berlaku (Republik Indonesia), dan cara perubahan dibuat. Jika dokumen ini lebih
spesifik tentang API yang di-hosting, dokumen inilah yang berlaku.

Versi bahasa Inggris ada di [HOSTED_API_TERMS.md](HOSTED_API_TERMS.md). Jika keduanya
berbeda, versi bahasa Indonesia yang berlaku.

## Independen dan tidak berafiliasi

Rone Arena adalah proyek independen yang dikelola komunitas. Proyek ini **tidak**
berafiliasi dengan, tidak didukung, tidak disponsori, dan tidak dioperasikan oleh Shanghai
Moonton Technology Co., Ltd.

"Mobile Legends: Bang Bang", "MLBB", serta semua nama, merek, logo, dan aset dalam gim yang
terkait adalah merek dagang pemiliknya masing-masing. Semuanya dipakai di sini secara
deskriptif, untuk menyebut data ini tentang apa, bukan sebagai penanda proyek ini. Proyek
ini berganti nama dari "MLBB Public Data API" pada 2026 tepat karena alasan itu.

Layanan ini membaca endpoint yang dapat diakses publik dan menyajikan kembali datanya dalam
bentuk terstruktur. Data aslinya milik penerbitnya dan seluruh hak tetap ada pada mereka.

## Tanpa jaminan

Data disediakan apa adanya, tanpa jaminan keakuratan, kelengkapan, kemutakhiran, atau
ketersediaan. Periksa kembali hal yang berkonsekuensi ke sumber resminya sebelum
mengandalkannya. Pengelola tidak bertanggung jawab atas keputusan yang diambil berdasarkan
data ini.

## Tanpa jaminan tingkat layanan

Ini endpoint publik yang gratis. Tidak ada komitmen waktu aktif.

- Endpoint bisa dibatasi lajunya, dipindahkan, atau ditarik.
- Layanan ini mengenal dua keadaan terbatas dengan arti berbeda. **Pemeliharaan** berarti
  pekerjaannya ada di sini dan tidak ada tempat lain untuk dituju. **Lalu lintas tinggi**
  berarti host ini sedang mengurangi beban dan menyebut host cadangan di isi respons. Jika
  Anda mencoba ulang setelah 503, baca `alternative_endpoint`, jangan menebak host.
- Tangani 503 dengan benar dan simpan cache sebisanya. Jika produk Anda tidak bisa menerima
  endpoint ini tidak tersedia, bicarakan dengan kami sebelum bergantung padanya.

## Batas permintaan

`arena.rone.dev` mengizinkan **25 permintaan setiap 10 detik per alamat IP** di jalur
API-nya (`/api/...`). Halaman web tidak dihitung. Permintaan di atas batas dijawab dengan
HTTP 429 sebelum sampai ke API, dan alamat itu diblokir selama 10 detik: tunggu, lalu kirim
permintaan satu per satu. Batas
ini bisa berubah; bagian ini akan menyebutkannya. Pakai kecepatan yang sama di
`arena.fastapicloud.dev`, dan jangan membagi permintaan ke beberapa alamat untuk menghindari
batas ini.

**Setiap aplikasi juga punya batas harian** di `arena.rone.dev`. Aplikasi dengan kunci API
sendiri boleh mengirim 1.000 permintaan per hari, dan lebih banyak kalau sudah kami sepakati
dengan Anda. Aplikasi tanpa kunci berbagi 10.000 permintaan per hari untuk semuanya. Hitungan
dimulai lagi pukul 00.00 UTC; di atas batas itu, API menjawab 429 dengan kode
`DAILY_LIMIT_REACHED`.

**Kunci API gratis.** Tulis ke <hello@rone.dev> dengan nama aplikasi Anda, kegunaannya, dan
perkiraan jumlah permintaan per hari. Kirim kunci di header `X-API-Key`, pakai satu kunci untuk
satu aplikasi, dan jangan menaruhnya di kode publik. Kunci yang melanggar ketentuan ini bisa
kami matikan.

**Ini batas sementara yang lebih rendah.** Batas normalnya 50. Kami menurunkannya pada
31 Desember 2026, setelah server gim memblokir kami pada 30 Desember. Batas ini kembali ke 50
setelah 3 bulan berlalu tanpa pemblokiran dari server gim; pemblokiran baru membuat hitungan
3 bulan dimulai lagi. Selama itu angkanya bisa sedikit naik atau turun, dan bagian ini selalu
menyebutkan angka yang berlaku.

HTTP 429 dengan kode `UPSTREAM_RATE_LIMITED` di isi JSON berbeda: layanan gim itu sendiri
yang sedang membatasi, dan jawabannya adalah menunggu beberapa menit.

Jawaban boleh disimpan dalam cache: sebagian besar data publik membawa header
`Cache-Control` dengan `max-age=300`. Cache di sisi Anda adalah cara paling mudah untuk tetap di bawah
batas.

## Penghentian endpoint

Endpoint ditandai `deprecated` di skema OpenAPI, bukan dihapus tanpa pemberitahuan.
Endpoint yang ditandai begitu tetap menjawab dan tidak dikembangkan lagi. Baca skemanya
jika ingin tahu apa yang akan dihentikan.

## Pemakaian yang wajar

- Kenalkan aplikasi Anda. Kirim `User-Agent` yang menyebut nama aplikasi dan cara
  menghubungi Anda, misalnya `MyApp/1.0 (+https://example.com; me@example.com)`. Kami
  memakainya untuk menghubungi Anda sebelum membatasi apa pun. Permintaan tanpa itu tetap
  berjalan saat ini, tetapi nanti bisa mendapat batas lebih rendah, yang diumumkan lebih dulu.
- Jangan mengirim lalu lintas yang menurunkan kualitas layanan bagi orang lain. Beban
  otomatis seperti itu dapat diblokir tanpa pemberitahuan.
- Jangan memakai layanan ini untuk membangun apa pun yang melanggar ketentuan gim yang
  dibahasnya, atau yang menyasar atau mengganggu pemain tertentu.
- Endpoint pemain memerlukan autentikasi milik pemain itu sendiri. Jangan memakainya
  terhadap akun yang bukan milik Anda.
- Jika pemain masuk lewat aplikasi Anda, pakai kode dan token mereka hanya untuk menampilkan
  data mereka sendiri. Jangan menyimpan kodenya, dan jangan menjual, membagikan, atau
  menerbitkan data pemain tanpa persetujuannya. Menurut hukum pelindungan data, Anda
  bertanggung jawab atas data pemain yang Anda kelola.
- Jangan menjalankan proxy atau mirror publik yang memberi orang lain akses ke API ini.
  Menyimpan cache untuk proyek Anda sendiri boleh, begitu juga menjalankan salinan kodenya.
- Jangan menampilkan proyek Anda sebagai Rone Arena, RoneAI, atau mitra resmi. Kredit di bawah
  hanya menyebut dari mana datanya berasal.

## Atribusi

Kredit yang terlihat **wajib** dicantumkan di mana pun Anda menampilkan data dari layanan
ini, di aplikasi, situs, overlay siaran, atau dataset yang diterbitkan:

> Data from [Rone Arena API](https://arena.rone.dev). Game data © Moonton.

Letakkan di tempat yang terlihat oleh pembaca data, misalnya footer, halaman tentang, atau
sudut overlay. Bentuk yang lebih pendek ("Data: Rone Arena API") boleh dipakai bila ruangnya
sempit, asalkan menaut ke <https://arena.rone.dev> atau menyebut alamat itu. Lisensi kode
sumber meminta kredit yang sama untuk proyek yang dibangun dari kodenya.

## Pemakaian: gratis, didanai komunitas

API yang di-hosting ini, seperti setiap layanan yang di-hosting RoneAI, gratis dipakai dan
didanai komunitas: uangnya membayar layanan lebih dulu, lalu pengelolanya, dan sisanya
ditabung untuk proyek RoneAI. Tidak ada proyek RoneAI yang memungut bayaran untuk akses,
dan sponsor mendapat API dan batas yang sama dengan semua orang
(<https://arena.rone.dev/buckme>). Sebagai gantinya, layanan ini untuk pemakaian yang
tidak mencari untung darinya.

Ketentuan ini berlaku untuk datanya, dengan cara apa pun Anda mengambilnya dari layanan ini:
lewat API, feed, atau halaman situsnya.

**Boleh tanpa izin**, dengan kredit di atas ditampilkan:

- proyek pribadi, alat komunitas, belajar, dan riset;
- siaran langsung atau video milik perorangan, meskipun platformnya membayar orang itu
  lewat gift, iklan, atau membership;
- donasi atau tip yang hanya menutup biaya jalan sebuah proyek, selama tidak membeli akses,
  fitur, atau imbalan apa pun.

**Perlu izin tertulis dari RoneAI:**

- menjual produk yang dibangun di atas data ini (aplikasi atau bot berbayar, langganan, paket
  berbayar);
- iklan, sponsor, tautan afiliasi, atau tautan top-up di aplikasi, situs, atau bot yang
  menampilkan data;
- halaman atau aplikasi publik milik perusahaan atau toko, meskipun tidak menjual apa pun di
  sana;
- turnamen berbayar, acara bersponsor, dan siaran yang dijalankan perusahaan atau
  organisasi.

Proyek gratis yang nantinya mulai menghasilkan uang meminta izin lebih dulu, sebelum memulainya.

**Tidak diizinkan.** Kami tidak memberi izin untuk:

- menjual ulang data mentah atau akses ke API ini;
- jual beli atau sewa akun gim, dan jasa joki;
- judi atau taruhan dalam bentuk apa pun;
- cheat, atau alat lain yang melanggar ketentuan gim;
- mempromosikan token kripto.

**Cara meminta izin.** Salin formulir di <https://arena.rone.dev/permissions>, jawab setiap
barisnya, lalu kirim ke <hello@rone.dev>. Pertanyaannya adalah hal yang kami perlukan untuk
memutuskan, jadi permintaan yang lengkap mendapat satu jawaban yang jelas; jika ada baris yang
kosong, kami menanyakannya satu kali. Yang meminta adalah pemilik proyek atau orang yang boleh
mewakilinya, dan kami dapat meminta Anda menunjukkannya. Kami menjawab dalam tiga hari kerja, dan
meminta izin tidak dipungut biaya. Izin hanya berupa balasan tertulis dari kami: belum dijawab
bukan berarti boleh. Kami dapat menolak, dan kami menyebutkan alasannya, dan Anda boleh meminta
lagi setelah hal itu berubah. Turnamen komunitas yang tidak mencari untung selalu diberi izin,
kecuali termasuk dalam daftar di atas.

**Yang dicakup izin.** Izin berlaku untuk proyek dan pemakaian yang disebut di dalamnya, dan
bisa disertai syarat. Izin tidak dapat dialihkan ke proyek atau pemilik lain. Izin hanya
mencakup pemakaian layanan ini: izin tidak memberi hak atas data, nama, logo, atau gambar gim,
yang tetap milik Moonton, dan pemegang izin memastikan proyeknya mematuhi ketentuan Moonton.
Izin bukan tanda dukungan resmi dari kami, dan tidak menaikkan batas permintaan. Cara baru
menghasilkan uang, atau aplikasi atau situs lain, perlu persetujuan tertulis dari kami lebih
dulu. Kami memutuskan berdasarkan jawaban dalam permintaan: jika jawaban yang penting ternyata
tidak benar, izin dapat berakhir seketika.

**Acara.** Izin untuk turnamen, acara, atau siaran berlaku untuk tanggal yang disebut di dalamnya
dan berakhir sendiri setelah tanggal terakhir. Penyelenggara boleh meminta izin untuk satu musim
sekaligus. Acara yang hanya memakai overlay Arena Academy tidak mengirim permintaan sendiri, jadi
tidak mendapat User-Agent.

**Belum publik.** Proyek yang belum punya alamat publik boleh meminta izin, dan dicantumkan tanpa
alamat. Proyek itu mengirimkan alamatnya sebelum dibuka untuk umum, dan 30 hari untuk terlihat di
lalu lintas kami dihitung sejak proyek itu pertama kali memakai API.

Setiap izin dicantumkan secara publik di
<https://arena.rone.dev/permissions>: proyek, pemegang, negara, pemakaian, User-Agent,
tanggal, dan syaratnya, tidak pernah alamat email, nomor telepon, atau angka lalu lintas, dan
nama seseorang hanya jika orang itu setuju. Proyek yang tidak mencari untung tidak perlu izin,
tetapi boleh meminta dicantumkan.

**Menjaga datanya tetap benar.** Beri tahu kami sebelum proyek berganti pemilik, alamat, atau
cara menghasilkan uang. Setahun sekali kami menanyakan apakah datanya masih benar; jika tidak
ada jawaban dalam 30 hari, izin berakhir. Kami menulis ke email kontak dalam permintaan, jadi
pastikan email itu tetap aktif. Nama dan email kontak hanya dipakai untuk mengelola izin, dan
dihapus saat Anda memintanya atau setahun setelah izin berakhir.

**Saat izin berakhir.** Kami dapat mencabut izin dengan pemberitahuan 30 hari, atau seketika
jika syaratnya dilanggar. Pemakaian yang memerlukan izin itu berhenti paling lambat pada hari
izinnya berakhir.

**User-Agent Anda.** Bersama izin itu kami menetapkan User-Agent, misalnya
`MyProject/1.0 (+https://example.com; P-2026-001)`. User-Agent itu menyebut proyek Anda dan
memuat nomor izin Anda, sehingga lalu lintas Anda dapat dibedakan dan diperiksa setiap bulan.
Kirim persis seperti itu pada setiap permintaan, dan jangan pernah memasukkan alamat email:
User-Agent dipublikasikan. Izin tercantum sebagai Pending sampai User-Agent itu terlihat di
lalu lintas kami, lalu Active; jika tidak terlihat dalam 30 hari, izin berakhir. Nomornya
bersifat publik dan tidak membuktikan apa pun dengan sendirinya: mengirim User-Agent milik proyek
lain tidak memberi izin dan melanggar ketentuan ini.

**Mohon dukung proyek ini.** Jika Anda menghasilkan uang dengan API ini, kami menyarankan Anda
mendukungnya di <https://arena.rone.dev/buckme>, dan setiap izin pemakaian komersial dari kami
juga memintanya. Dukungan itu membiayai hosting dan waktu yang membuat API tetap gratis untuk
semua orang, dan sponsor kami beri ucapan terima kasih di sana dan di halaman depan. Aplikasi
dapat membaca tautan yang sama dari `GET https://arena.rone.dev/api/buckme`. Ini saran, bukan
syarat: izin Anda tidak pernah bergantung padanya.

**Sponsor dan izin itu terpisah.** Menjadi sponsor, termasuk App partner, tidak memberi izin
pemakaian komersial, dan izin atau pencantuman di showcase bukan sponsor.

**Jika ketentuan ini dilanggar**, kami dapat memblokir lalu lintasnya atau meminta
pemakaian itu dihentikan atau dihapus. Biasanya kami menulis lebih dulu.

**Pemakaian gratis tetap ada** seperti dijelaskan di sini.

**Kode sumber berbeda.** Ketentuan ini mengatur layanan yang di-hosting. Kode di repositori
ini berlisensi BSD 3-Clause di [LICENSE](LICENSE), dan lisensi itulah, bukan dokumen ini,
yang menentukan apa yang boleh Anda lakukan dengan kodenya, termasuk menjalankan salinan
Anda sendiri. Data gimnya tetap milik Moonton di sana juga.

## Perubahan

Perubahan yang membatasi pemakaian gratis diumumkan paling lambat 30 hari sebelum berlaku, di
sini dan di <https://arena.rone.dev/whats-new>. Perubahan tidak berlaku surut terhadap pemakaian
sebelumnya atau izin yang sudah diberikan: izin itu tetap memakai syarat saat diberikan, kecuali
pemegangnya menyetujui syarat baru. Satu-satunya pengecualian adalah batas permintaan setelah
server gim memblokir kami: batas itu bisa langsung diturunkan untuk sementara, supaya layanan
tetap berjalan untuk semua orang (lihat "Batas permintaan").

**Baru mulai 1 Februari 2027.** Sampai tanggal itu, ketentuan sebelumnya tetap berlaku.

- Setiap aplikasi mengirim kunci API-nya sendiri (lihat "Batas permintaan"). Permintaan tanpa kunci
  ditolak.
- `arena.fastapicloud.dev` memakai batas kecepatan yang sama dengan `arena.rone.dev`, dan batas
  itu tidak boleh dihindari dengan memakai beberapa alamat.
- Tidak boleh ada proxy atau mirror publik dari API ini.
- Aturan data pemain untuk aplikasi tempat pemain masuk.
- Halaman atau aplikasi publik milik perusahaan atau toko perlu izin, meskipun tidak menjual apa
  pun di sana.
- Pemakaian di daftar "Tidak diizinkan" tidak diberi izin, dan juga tidak boleh untuk proyek
  gratis.

## Penghapusan

Jika Anda mewakili sumber data atau memegang merek yang disentuh proyek ini, dan ingin
sesuatu diubah atau dihapus, hubungi kami dan permintaan itu akan ditindaklanjuti. Anda
tidak perlu pengacara untuk memintanya dan kami tidak akan memintanya untuk bertindak.

Sebutkan materinya apa, di mana, dan hak apa yang Anda pakai sebagai dasar. Kami menjawab
dalam tiga hari kerja dan menyebutkan apa yang kami lakukan.

## Keamanan

Laporkan kerentanan ke <founder@rone.dev>. Jangan membuka isu publik untuk masalah keamanan.
Cakupan, ketentuan safe harbour, dan apa yang di luar cakupan ada di
<https://rone.dev/id/security>.

## Kontak

- Operator: PT RoneAI Teknologi Internasional (RoneAI), Kabupaten Boyolali, Jawa Tengah, Indonesia
- Pengelola: ridwaanhall
- Pertanyaan umum dan komersial: <hello@rone.dev>
- Keamanan: <founder@rone.dev>
- Situs: <https://rone.dev>
