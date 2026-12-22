from __future__ import annotations

import base64
import hashlib
import hmac
import sys
from functools import cache
from typing import TYPE_CHECKING

from app.core.config import SECRET_KEY

if TYPE_CHECKING:
    from cryptography.fernet import Fernet


class KeyDeriver:
    """Derives stable fernet keys from the configured secret."""

    @staticmethod
    def derive_key(secret_key: str) -> bytes:
        key = hashlib.sha256(secret_key.encode()).digest()
        return base64.urlsafe_b64encode(key)


class CryptoManager:
    """Encrypt/decrypt helper used to decode private upstream route prefixes."""

    def __init__(self, secret_key: str) -> None:
        # Imported here, not at startup: the Worker's startup snapshot has a memory cap and cryptography is about
        # 0.8 MB of it; addresses are decrypted on first use anyway (`_decrypt`).
        from cryptography.fernet import Fernet

        self.key = KeyDeriver.derive_key(secret_key)
        self.fernet: Fernet = Fernet(self.key)

    def encrypt(self, text: str) -> bytes:
        return self.fernet.encrypt(text.encode())

    def decrypt(self, token: bytes) -> str:
        return self.fernet.decrypt(token).decode()


def _worker_decrypt(secret_key: str, token: bytes) -> str:
    """Read a Fernet token with the Worker's built-in WebCrypto.

    Importing cryptography there costs about 0.16 s of CPU on the first request of every Worker copy, out of the
    2 s it has for all it does (see `core/http.py`). Fernet: version 0x80, 8 bytes of time, 16 of IV, the AES-128-CBC
    text, then an HMAC-SHA256 of all that. The key's first half signs, the second half encrypts.
    """
    import js
    from pyodide.ffi import run_sync, to_js

    key = base64.urlsafe_b64decode(KeyDeriver.derive_key(secret_key))
    data = base64.urlsafe_b64decode(token)
    signed, signature = data[:-32], data[-32:]
    if signed[:1] != b"\x80" or not hmac.compare_digest(hmac.digest(key[:16], signed, "sha256"), signature):
        raise ValueError("The token was not made with this key")

    def options(**values: object) -> object:
        return to_js(values, dict_converter=js.Object.fromEntries)

    subtle = js.crypto.subtle
    aes_key = run_sync(subtle.importKey("raw", to_js(key[16:]), "AES-CBC", False, to_js(["decrypt"])))
    text = run_sync(subtle.decrypt(options(name="AES-CBC", iv=signed[9:25]), aes_key, to_js(signed[25:])))
    return text.to_bytes().decode()


@cache
def _decrypt(token: bytes) -> str:
    """Decrypt a route prefix once per process; the plaintext is fixed for a given SECRET_KEY."""
    if sys.platform == "emscripten":
        return _worker_decrypt(SECRET_KEY, token)
    return CryptoManager(SECRET_KEY).decrypt(token)


class BasePathProvider:
    RONE_DEV_KEY = (
        b"gAAAAABoeVABaPKjWkRGpRV7c7bmRASNq4aZcN_cLGeeWU0OSNFtWLahn4mn9AYq4PqpkJKjA8rx4-Jk2oqjfLTB7l3u9tC_ufGi1x5IcdWrinV26tcdotw="
    )
    RONE_DEV_KEY_ACADEMY = (
        b"gAAAAABpaSKzi3z9M7b34iNDxcorLbqIM4CPoZ9-7a8oRpsPPyOUp9V9_ryz73YtFxetZnSCeN-45aLRCAMCZ0BuSPFaMBi1KOXC8b9IYEoc_7ugqf08F8s="
    )
    RONE_DEV_KEY_RATINGS = (
        b"gAAAAABpai4vioAXeSKebTbTHF4axGxoDSpemtjS9eO7mr-ZSmAQW4L88-GD50EMTT_lOXIMceQC-HsJ_P0f2_22t-d43e6srAl1UxQfuAN3MjeqjB4-Kd0="
    )

    @classmethod
    def get_base_path(cls) -> str:
        return _decrypt(cls.RONE_DEV_KEY)

    @classmethod
    def get_base_path_academy(cls) -> str:
        return _decrypt(cls.RONE_DEV_KEY_ACADEMY)

    @classmethod
    def get_base_path_ratings(cls) -> str:
        return _decrypt(cls.RONE_DEV_KEY_RATINGS)


class BaseUserPathProvider:
    RONE_DEV_KEY_AUTH = (
        b"gAAAAABpv9lxb0XK9Gsa41L-d2gn4qZ2hEM9PXFV83nVXYUddiyUOAsev0SpyJ3uXuwLjlpMmZIO_267f7C1QKQGZWRjy4p0lTMlkNnVKVK1tqZeJ5eCg7W9xkRc7ALT2BqGbg2Y65LG"
    )
    
    RONE_DEV_KEY_DATA = (
        b"gAAAAABpv9n0ZIXgs7cuHKxXhR5-41rdZ2mbaSVT0VKUrfvtr3nkKYSFgIb-MhShVpkgujWBc40ID4jw0NShGVsPCPuqj_9EWg6qy_Idn1I0Uv3D7wlinm3wN7_TeGecSiLcSFoqSdxO"
    )
    
    RONE_DEV_KEY_STATS = (
        b"gAAAAABpv9o31xVMkulczTaQAkXyGYT48lgg5mXwspF5f3eOtHUl_G7KIRvxDzmM46Y5FxSlheJy2Ptty7dniI3-a-vQNJBJMhIxEHMzv92yeFakKzONZAQnq-VTn2wceB_Ic9yJLkRK"
    )

    @classmethod
    def get_base_url_path_auth(cls) -> str:
        return _decrypt(cls.RONE_DEV_KEY_AUTH)

    @classmethod
    def get_base_url_path_data(cls) -> str:
        return _decrypt(cls.RONE_DEV_KEY_DATA)

    @classmethod
    def get_base_url_path_stats(cls) -> str:
        return _decrypt(cls.RONE_DEV_KEY_STATS)

class UpstreamProvider:
    """Source numbers and routes under the upstream base paths, looked up by name."""

    TOKENS: dict[str, bytes] = {
        "academy_posts": b"gAAAAABrCs12eROg-CgpEDWqRTP40iOlT7cExTG5BQCF5I2nnUsXe9DIznddM0WPmKUV5x4NuFPrxmSse6KytmNxUVZSoDlLBw==",
        "academy_heroes": b"gAAAAABrCs12Ue2xmbP1XrXPQgclWNhgwlEI8utNkWu9ZJY0k3iaGlfeVC9I-d4F5QJImFsmqvu0Lmv7T4ryL57QxIq9vyvaFw==",
        "academy_roles": b"gAAAAABrCs12OdKMlPuwsT73fG7Tup8KVNNIMm1tPEhTQ1heAEfwbV3Wqn4l_-pVM90H7qjEM556hyoDBEr4esG3tXe9BsS_9Q==",
        "academy_equipment": b"gAAAAABrCs124ALMAhvs-bxNqVofRQxTcamAzxnqHSF3xyNM1k5yn7rIan6l7_jyXR_Lo2CvoDVNN3AWDM2OgDrfDtmLFV8vTg==",
        "academy_equipment_expanded": b"gAAAAABrCs12jHLmk50oz9gtNbTMO1dArnYPLe39NDZXOz4yATlilUknLz1jL3Tgzu10rvuHV5qOOgdVOk6OejJrw9kkvBldhQ==",
        "academy_spells": b"gAAAAABrCs12Dolixy6T_1QRqr9dRIk-E-nqETfzIXLpIskSEc9vI5mZXYCUKubHiFiF-7afBEJ4Zzxi7Z7YGewcBaPS7N0J7Q==",
        "academy_emblems": b"gAAAAABrCs12VvbpXXdCR8v_hH04BRGFn9INKkpwIt-0U5XOkTcWDRbkTT-MH_VvDXPsdUkEhfZKB2immdpGO4wnGwloDpl_yg==",
        "academy_ranks": b"gAAAAABrCs12-rzvpnhtkBlDYUDg_zu9mRnymd91vsFtAoVrAiep8iAupkNePnWeab9hc9z5fiMfhoRjKKCatoo_5YyjWB4fUg==",
        "academy_hero_stats": b"gAAAAABrCs12day5dQJIRmQnT-8twdpjo2fJIOZpiIMqn0aOxq9B3m3fgXEexpdnW-wWGWXWji2GGE-poCXwAfbDiaeQBqNG6A==",
        "academy_win_rate_timeline": b"gAAAAABrCs127BC3uzau5EZrd-qZJbSDEiOtAcEWXl48uZnVVlcdTScePgqXQYeDL_cJh_xjAXQn8h2osnk61G2f2AZ94QbcnQ==",
        "academy_builds": b"gAAAAABrCs12DlY_OmZhr53jK3rm0HiFCOqUaWg4VHCRicPBp9CJmt1SZYPnc5TEcD5KqOpgpjURBnKOpZXC4TNHAcFqNwjW0g==",
        "academy_matchups": b"gAAAAABrCs12K9cVP1Pg70VbcjpdgfYp2Iw82WDuEscrk4yZCyEQszn3RCJjEx9kmdPyjIGwWJY_Xq8_OvGEp2uCUH3Xwi5dBQ==",
        "academy_trends_7d": b"gAAAAABrCs12YpEr6A04hZ6grGDZyCtMkRzb9SFvzFRYQVPS4EFPRqhhSYt_PyJMGgiGqV9pcwgqmCkSbCqqNrt950EHpFAN6w==",
        "academy_trends_15d": b"gAAAAABrCs12GC7zC5ts6kR2REQ9qewHLwlM4vSPxhF4WoKpQjT6QBi8xCiGXUqfK6qHvi4tOtzBadCWvTcCFvrcxt1-97s9Uw==",
        "academy_trends_30d": b"gAAAAABrCs12moqRkzUed-gibWQWvsFdybBlHW6SF_NKpoHYMY0Rm6cQgwwwudj13dYj5Akkf_eWA8v2Tue1TEv8DDFJ7Z4Yjw==",
        "academy_recommended_form": b"gAAAAABrCs12Y8YC25RP-kV6lK_Pzs67ZAf1-RcT8p9vI0qBgbGeGgUplTRned9ym3rv9XTp8-lwTTEGdbQ0c8_z9AAmX8H7TA==",
        "academy_patch_notes_form": b"gAAAAABrCs12XajCu6vtpsJ91_MEbAVXukucSELdwtfUCHlmEzvkvtyWMVHiH9ejyXNwudwZR9FtrMRU9SNr3r_oKK0hECXzow==",
        "academy_posts_object": b"gAAAAABrCs12FVnX011eh4hJm1hIT-5MWumzi3IehoZkN8BqJuG5kzSIzPnqMKe1yOuwWUafLvWFud9vP18FLtHlEyKNx6TiIA==",
        "academy_catalog_object": b"gAAAAABrCs12iWcXjbNEMftk9njuAx9GwgKORyXzoBtEqSraZoIfIiMjeZCVNAeKv9okCDShykQ663wgs_geBNCOsNVZ8GFVnQ==",
        "hero_list": b"gAAAAABrCs12ZFeqRhCnCGHX0atQ16FS3PJDJ5tiHxkLHY2DHSqymK8dCcN5IizOtqkFXvg_XFtwpNSytjLPQgtCKN32qDlWNg==",
        "hero_skill_combos": b"gAAAAABrCs12pBH6qQn8cdUT_FaDp2KBIiEXGISkn5pfSTcRFYf7RlBqw5GmM6cIZSoXqc0OaPp6Bb3FMlApcJrnuapJbIQ_Lg==",
        "hero_skill_combos_object": b"gAAAAABrCs12BsQ4-nKvC9l69hmZIdZt2AcD_d6aCh78ZXQ7mMJ67uyO4-LVAzzZWEtvNpJmoTw7M2DGlvTa1qcAhSoSduFpFA==",
        "hero_wallpapers": b"gAAAAABrCs12ks5BvVZ40wJvCH0tbkh3RtB4cQDGr9Jo6_kRNEe1ZR1S5Wu2GhcFZh-UuWZffOTrhEXBniilijHspb2fRoJ06A==",
        "hero_wallpaper_channel": b"gAAAAABrCs12NeaxjtGpMBYG09_YIvKBkF4OhN_XXMcX6rCcezkrZfoZaKA_Pg9M6gfI1huWJkvxHm7TeN2hf_vm-OAIWjc0sg==",
        "hero_stats_1d": b"gAAAAABrCs12qGy6VSOHlwRI_kFcGleDERatQbcDDvwdneQ4y6RkFr9HyVO-dHKmCo10BGSGrcDnoCylO9cUwa1-UwckVtE6Rw==",
        "hero_stats_3d": b"gAAAAABrCs12xk06asYcKGKhj2Vp_sZCvGLbn89dj0lIs89ojIZ1qKR6GKB2J3IfQFqfFa1w_1WRaf1PjG1T6Cvbqqe-El4opw==",
        "hero_stats_7d": b"gAAAAABrCs128aujQKRCGbav_8ZP1lQ_S6G7SRz3toAeMzkRmaatV3x2vf2I380pHPmsHZYE2ocxlfmLaSZKgJHdspu5_UpREw==",
        "hero_stats_15d": b"gAAAAABrCs12b-scmFS0u8D9tIILDEt847-R5E0nYoqnGlfuru1FOPnEbMRuoMZBJib07w6XCQkPk9rjlOU0sovi5E-gYjteYA==",
        "hero_stats_30d": b"gAAAAABrCs12lDWchCq8W18_zsCUq-MTih3lnb5C0h_7slS9eNOSLITdbJ--V1JKZMckjPTQ1CTBJwBC-9OFm_VBAq0a7U70Wg==",
        "hero_trends_7d": b"gAAAAABrCs12eUbDwyThEnJyU4J7INSJsPmlbbpG2F89CP7crkgMnh-ayq_REiFhOgAVUWNC02U_zLEK8lHDjwCGuuvpwpR-Lg==",
        "hero_trends_15d": b"gAAAAABrCs12uIsorEGw5Jp5Z8YVkzArURMynUT4T1bKNe42swYw5oqqmdpgvQM85xEAsgo9Xr8c2AV0g5mx3HvE_GdUD82QNA==",
        "hero_trends_30d": b"gAAAAABrCs12CwK5BRbmcI6jppMzyp4Hbya_2RG2dsf6Vn8AojyzL91S2wDfhLvW8DnkDUB70x_30H5Ec5dvs_J13AgpxLPotQ==",
        "user_info_activity": b"gAAAAABrCs12emZV8h25ndZ-dJuoruH1SRcm7XKhc7s7prah0jgVveWplh0THQOVrfYdUu_1Y3wggT6Qs6UGHGUqQBZkALDB_w==",
        "user_info_app": b"gAAAAABrCs12odnqhWlNw7jm3zfZKH6EFtORlRp-uY9q0tNx2zri8xx8zmcAEToK30PV4k9gFUjRWwnSeLo3KT9W7jGVGDD8Hw==",
        "auth_send_code": b"gAAAAABrCs12yheW0p_1tNlN5u25388e2FzeX58ND9FAbn37P86gHKUi_o1MIkjA_frhy0xpL2CP1nDifOCmcj_J2s2sSkqUKw==",
        "auth_login": b"gAAAAABrCs12aeaiAb1LvKlgWGIBTiLvvT2NCf99ndONJhAt8Ls-ItGgClV8htoreGTn0LfKXXuEe3WWyTza__34k1pGvkgEqg==",
        "auth_logout": b"gAAAAABrCs12QZ1M46PqWTsg_5tybksJbZPO1mh1dLeRLXnMZp8jADHnW52fBCjqW_jMvc4BDoj_AZflIKdPdoI1PvGuOpWV3A==",
        "user_info": b"gAAAAABrCs12vrJrAaDOo405wVDQRUjKPqQsa67w261NWNX2SeyZIsXLmsVhfIlG87shHkzI0ThyxwYRVDhUh60v84k3zyJ6C1nhFlGG7B9-ee9uD0TJa6U=",
        "user_stats": b"gAAAAABrCs12rklCbT12GwJG0DOCoFwYkoVp9cvI_kvCpEYR1FpJDgo8_E8ZPSMAAiT2vqhfZOmW-oiv_1Yp99Bc40CcFeK-U4MMq4qP1DqbX_s0dfpKv2E=",
        "user_privacy": b"gAAAAABrCs12Zm6S_b87VEh2OuusgBRgm15U1fMza63nf0ToWaOJTQeRAsWccwa4ziS0uzVTD7w4sc0e_a7wE3kKbqnkS5S5TZfQD_mMq3UBrlUqKdBBtaI=",
        "user_seasons": b"gAAAAABrCs12L4_B_1icT_Peu4yLPi6CJTzh4o0-M43znsdpI9YmLOHIxGGBtGpWKUcDeggsLw6DdTfD_GRWBQd4h8cyMGSgy04glJCqZL0Bf13pooysfsY=",
        "user_recent_matches": b"gAAAAABrCs12zTpz35fMavXL3VIlrucfl9RMSB59w64mY3qtz7wDv8V7UdWJcXCylCevSPueD3m3nUptf2La5ex5JxUKtDsYGKGXK0dd0veXvw4jt52iRZw=",
        "user_match": b"gAAAAABrCs12D5Xx-Fq76zhDiOJokXw1B8EngoAOC6Sb4svWw3se90SLXOxQmZG1mhClxnoJN78c9aWQL5xzgjrWGgZmq9GHhe4H2MaSuY7lPpcgy5hLKmA=",
        "user_frequent_heroes": b"gAAAAABrCs12nkI_LgI6f2CqEC_uIbJ_XmtEKM37e67-z1Txace7S4_VXGBMIYTpAXSc_F1ZL6ae4o805SYm5MSrUrwqB1SR9jWBRwBnxje8GiBlqPMgGJ8=",
        "user_hero_matches": b"gAAAAABrCs12fGAiD4l6lroGTGQXGstgN0MR1WXKPvZ19e6Z7DMjDHXzAkfvhKkFKhXy6tvd1GN7M6LgfgkpunVfGH6X3OA5O7M8srqvd0HYX7b1fmoOj54=",
        "user_friends": b"gAAAAABrCs12ajBxNngrd4XnYE8o_x78uZrxEFeZl9ey5aCilexr7nL4l0vucRt8py3oYMZ1uMh2_sg8DdxkpuL69adfRX7vBZtxh2YC3Ph-BzV7ZAbCBiE=",
        "ip_lookup": b"gAAAAABrCs12S51LhiWUkZdygj2uJ_QP7of0yHdJBs35-oWjX5n-HcL1h__LNh781WFQ31hEE1dDh_gz7JKn_jCieo5bbTbZlw==",
        "news": b'gAAAAABrJDRgDeHlWmI3knBg6fdqHc3Dt_h7ZUzLKLTw24SllRgZLBPGTwxnZizLqaTviOwC_e1N6nYMT8JRD1EO3IsMhzYIYw==',
        "news_object": b'gAAAAABrJDRgGm3sJYnhOMD_ZH8aPCoZVpJ2nhbs6mErimvkvW8ytqpNUjv3-aAF2XGQGcDVDA85qDaP0oDgH7KLOQxw4JDn1A==',
        "news_channel_for_you": b'gAAAAABrJDRgbYzMnuR0lQqU4jTr6SflMMITh5X5_r-7hfN1QS3-EyNAKI1XYmC2sj7s8qPQR2cHU4J0O3cgIQ_bYmIiwhKFDw==',
        "news_channel_patch": b'gAAAAABrJDRgiQ5t5gjdSUnaq8Q8KbZO6BPKUFpeSUtjTWlLUHsM2LWhNgfNn6Sd88P4lQEYD6mPM8TVsA1JzZVO9ll3uq-hrQ==',
        "news_channel_events": b'gAAAAABrJDRg7_qES3umxxf_rH4oRdfX48RJrIytiexUTp-lBpoXJ-mFVK8LQpmLzwFN73IswJxQIn0z17DzP9_Pe3KS18fKkw==',
        "news_channel_esports": b'gAAAAABrJDRghH-GTP_nPFjBsInAIgMCKiKuH-fuwzd0EkoLh8jUen4ey3R8R0agsyXIYq2GGArdeBlgSVIXortMxscYB4ZoIw==',
        "news_channel_bulletin": b'gAAAAABrJDRg5rWHzHWR7aqLKqWhYgKKiqRRF6pZ714SzwyyglyDny2SuEt22vKpiqoTHiSjevUTrbhyzJyZ8VF8U63MFFiRVQ==',
        # The lore site's API (hero stories, regions, collections), a different host from the content source.
        "lore_base": b'gAAAAABrJD4-5IrMfA8D5OlDL7z6HivBy5HrJmveakDea1BNwSlBurpSOrElNPr6knHq2ZqgSN8Be0A32I_OHPDi7m87qikb2gZG-LZd1jj9ycdyO5oN9IrN1fIVR9Anv7tnHGCCul3x',
        # The official site's video page (five channels) and fan art page (five channels), in the news source, and its
        # home page banners (their own object in the same source).
        "video_channel_for_you": b'gAAAAABrJP6fOzag2D95F9XvHZ5AY66BsCeF7A-OWTlbISCkmX_BPSmxmGQ_pYyrsaK4j4O6aOd4YN3dEeP59UUrlmK1rcTo2Q==',
        "video_channel_hot": b'gAAAAABrJP6fwGJe9vrPKPyJJZ6ZOooGgocfmsa-4truPcstlS8OlgDsLKBc_0KXtQf5nlKguy4L6w_PkHlmiNerL5nFhMhcWQ==',
        "video_channel_heroes": b'gAAAAABrJP6f8r2_RR413mp6wgazcWjPE1XKK3PXJXOZOPGARRzXBenjavMrbiMgvKq40aUkLgCv_XVT0Ojtbu405M-ShmhYcA==',
        "video_channel_patch": b'gAAAAABrJP6foAT-A4q1AePwtCwjcn7DT5ZBmQe2HuYWF1e9tcd4RX9MFaMyX5sIMFstQBhUOJLwRVIE2udYyAdYBjsoERe8RQ==',
        "video_channel_skins": b'gAAAAABrJP6fa5i-Me0O1bosBZ_h7SmUrHrhgObX59WxXZZukQzhFLfhfnOmd2pT4cHuhVnXctdjwYr0I_UepzuT8zFP8WbBxw==',
        "fan_art_channel_new": b'gAAAAABrJP6f0BFSWrpQycSKJjSIvemQPxM5-XH_Dxj7c1AM4haEPcMyeotkNI4cfTw-CJ_5IxjI5kvpphvo0DXHtMfhFDIk1Q==',
        "fan_art_channel_illustration": b'gAAAAABrJP6fPm9EcBiBWAhFMji55ldp4LkUkAqnZCD_3ojUqVLrEb-C39eeTDGNOyJazcNxKt4BmrYrUn_xkGbTE2uY0EsByw==',
        "fan_art_channel_design": b'gAAAAABrJP6f7ylHB8dTFN0cSCKK__kBdHE8YjWaYWAoMik7edpDklxVoheMn8sWV0kh5wgFh7dNvjfxgIjRWGBDm18IUrzcqQ==',
        "fan_art_channel_comics": b'gAAAAABrJP6ffpIqU_Fm6Fp1jNEKGmc5q97Ip1JFilFyP-rngpMtsOYYkT5Ox5bIk-kzIaz6xIw4-HnPjtiLjNMIoxFxCM027g==',
        "fan_art_channel_fun_corner": b'gAAAAABrJP6fLfZFzlTf49lW71t-2by8Cuc75oTjDVvKW6_RQXVxF-o4yX6EgNKADbbk75Np1yEpW-6yQeY3fkgrpQm0cMU7oA==',
        "banner_object": b'gAAAAABrJP6fxmg2Im2QBniREoZi0BVlnzGhf4qNa0Z2LeS2t_6q8dJb4MXaugXeUpG7-WTAYvTuUshwr_QI5dFPwbW67mJWpw==',
    }

    @classmethod
    def get(cls, name: str) -> str:
        return _decrypt(cls.TOKENS[name])

    @classmethod
    def get_int(cls, name: str) -> int:
        return int(cls.get(name))


class EsportsSourceProvider:
    """Base URLs of the professional-league sites, kept encrypted like the other upstreams."""

    ESPORTS_ID_KEY = (
        b"gAAAAABqyhNRY32iMPHA-ETn6gOPe7BqhN8TeJCggzDrMqsvBgzkao5Ea7zZE-dq3eElHN8UjC6bzpaZ62LZ06UxTTR7bLNdWb8YMGIQXO4QmqADCyhPuzE="
    )
    ESPORTS_PH_KEY = (
        b"gAAAAABqyhNRpD5pDEU1nSWncnLRIBwaAdRlP6bEgb3HIt7XRs34Qnn67_vTUeL9D5Xl_l7T2rEoBo8Qzw7cFbnBH4iGhqBiuT4hymFk8otQn5hboHuIDOs="
    )

    ESPORTS_MY_KEY = (
        b"gAAAAABq3Y-9h4i3wa997EEM0kBo6BQIpXY5e7vyFnc5fyna7f_xVSse6KffAx0R3eIyn1DDb7d1aG5XVAVlw9sjc5flRZtP0tIcPqkZnYRwDMNgSC12hPVTrr9Wy4-QcJNyuJLUfelW"
    )
    ESPORTS_KH_KEY = (
        b"gAAAAABq3Y-9lqLeis5HLoyh295J2QekDW7_wnZ-waOiyIj7KWWl1p2mymt4qb3XYhTAqYrRvsdPtoRGFfI7ybbKeZdRSEFaTS1BjkOY6tsAsVcCOM_bQTM="
    )

    @classmethod
    def get_id_base_url(cls) -> str:
        return _decrypt(cls.ESPORTS_ID_KEY)

    @classmethod
    def get_ph_base_url(cls) -> str:
        return _decrypt(cls.ESPORTS_PH_KEY)

    @classmethod
    def get_my_base_url(cls) -> str:
        return _decrypt(cls.ESPORTS_MY_KEY)

    @classmethod
    def get_kh_base_url(cls) -> str:
        return _decrypt(cls.ESPORTS_KH_KEY)

    @classmethod
    def all_base_urls(cls) -> list[str]:
        """Every league site, for the tests that check no host leaks into the repo or the website."""
        return [cls.get_id_base_url(), cls.get_ph_base_url(), cls.get_my_base_url(), cls.get_kh_base_url()]
