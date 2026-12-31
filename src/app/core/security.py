from __future__ import annotations

import base64
import hashlib
import hmac
import sys
from functools import cache
from typing import TYPE_CHECKING

from app.core.config import ADDRESS_KEY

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
    """Decrypt a stored value once per process. With another key (a preview, a fork) the endpoint answers 503."""
    try:
        if sys.platform == "emscripten":
            return _worker_decrypt(ADDRESS_KEY, token)
        return CryptoManager(ADDRESS_KEY).decrypt(token)
    except Exception:  # noqa: BLE001 - each library has its own error for a wrong key
        from app.core.exceptions import AppError

        raise AppError(
            status_code=503,
            code="NOT_CONFIGURED",
            message="This deployment does not have the right ADDRESS_KEY, so this endpoint is not available here.",
        ) from None


class BasePathProvider:
    RONE_DEV_KEY = (
        b"gAAAAABrNnSVDVZy9ZlC-JCbGackKP41FgXCXe_Ty6r7Vb5OAf9B4FeMBEKUVkMU-c7uMh2c436WiH6MXE_Ryiw0K8DUKy0IoYcTWYN-emDzSJfNYdIjLHk="
    )
    RONE_DEV_KEY_ACADEMY = (
        b"gAAAAABrNnSVAL_zrz-bUm5_b4IOgI-zusjyXIa7YUmIfMJk_VjiZzw8b1I8DdpS8wabjDIplSUzKK33ngcRDu1oFKBn655lyqvZn5HNbImHEQZe0IhIUVo="
    )
    RONE_DEV_KEY_RATINGS = (
        b"gAAAAABrNnSV1UhG229aFSSNKiR7TtHzn_DOqlnOY-r-vjO0TVtT-7oVMa4mwEbgywEMgcFiPdU_1kgF49JQLrUlo3D7EtsuKlgDvZyp-1F-xHUSTf-lbWg="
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
        b"gAAAAABrNnSV1GiojSkCnTn9Cv9_rroSlioZg4-p5Dh_x0qFBxoK7xxE_Dx7_czde232HfoolWr7gKcZkyyS7DNdI4-A1HnOoAqSspHZ-8jvOtxe9_Y3to1KZjDrBYnrSALUt71CI11_"
    )
    
    RONE_DEV_KEY_DATA = (
        b"gAAAAABrNnSVw-GqLi0SN2E0t1jweFdg_DaP5X6Pwz2FGvMYIQHl4JEM7dcZg69TvfFPhysiQxa7DkLquGwILr61EGgW4XMf_c2nLwA5cKHlthb8iIH9bEoWa4S0He0mzFpyLKRHAQk0"
    )
    
    RONE_DEV_KEY_STATS = (
        b"gAAAAABrNnSVmZcPr56M7gJWEfyfB2jCI90FovJKQu2VveZmRwRzU43Q0ZJ56AgkdOPk-iiDRgQv0ZflS29G8Vpc80tiJGFvzG0LayJuBu0ITb1_j2i_j_ByT_M1hXpsm_XcgkFdGhFF"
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
        # The game's servers: hero, academy, news and player data, and the hero ratings.
        "game_base": b"gAAAAABrNnSVl8Qzb177k5KM7ypgHR_ALGhE4Ug1sy_LTY5UNyeFOb9QLFP08wkbcZjnKWBf56EViByHCilL2sfnUsJl3VJ5l_TTCmdp1Of-d9lZhoUEtlSHMjdjTvoZGY6WAxOmly9p",
        "ratings_base": b"gAAAAABrNnSVufH8vUv0I5DRPuMRU9y9KZIBFw-hmvzqGG5NGpn8o7oCzU6zj1n9fyzH9E_TcJQZOhj0TDcJ2Tue9xtejiLXZbuj74s9e7v0GWYcG75Z8iLgDwVX2QmCvgVY4YkKHYqs",
        "academy_posts": b"gAAAAABrNnSVKM24Iqlqfm4dr2NmsojxxeKc7ScKAiGRiCoVsZyAZVI0MLTwG0wYZJ9_zkUV2PbNb7XCC-X9Yb_5VAWTtbz5rQ==",
        "academy_heroes": b"gAAAAABrNnSVlaSGT8wz-fwZNwUm6kBff_vk8cJnupCoLvizbqthkMKYXBy8xYfnqbivCYa9H4yV-PxPwzxfrlh23B9BOtqusg==",
        "academy_roles": b"gAAAAABrNnSVuEeknWniU4iEZD7lFK6-uel2QOfGMXRwyTYVzXPoeFVfAXnJ8MQVC-HZGmyDxiD9qTCGUkptfwB3mtqvR7UiMQ==",
        "academy_equipment": b"gAAAAABrNnSVKKCAOa9SEM5fEcajUrvxVqYBsf3YjY7LVdVKjyTMwz3qCT-4kqLu78LjQAPNw0vdJTp0D_z5wLyUhLk8EUKnXw==",
        "academy_equipment_expanded": b"gAAAAABrNnSVXe_c5SQJnsQ89YIVnFoPC1bEoCyB0hTuLWGhCbzmRzYdjUzHStKvkxTK9MifI1wq75zvk3Sz2tsOv7z8hvX7DQ==",
        "academy_spells": b"gAAAAABrNnSV5H_-jvmM2oHffk8uIHhgAYWUnWts_4iA_EgfD9JUtHO2r1KwNhBI-jkhrHrFeyzRUp2h4ml05P68Vxy9uta_zA==",
        "academy_emblems": b"gAAAAABrNnSVRbNSUkpPvVqCDieUoShbMlimHs3Fv6ncFSwDI93c9rCJTml_fd9Zwl9HigFBoAcl7WnmmdtdULVolzhIRWRgwA==",
        "academy_ranks": b"gAAAAABrNnSVHMfxLGEMzgBs9mWW_AzIzy9BVta8ZAuQWKNlUxqv18XALATNoKs1OZ2WgwCiZXzHYCTvfY8EvfixiO-J3Y7rwQ==",
        "academy_hero_stats": b"gAAAAABrNnSVJwkNij58b2J8TIz4w0YEEpEmtxPtuKgdLwfgiw6Ukhm-7Zp8859JUDurIpvQj9qkAp1MRYmLmzm5kbqjh9VCbg==",
        "academy_win_rate_timeline": b"gAAAAABrNnSVEeVPEKkK9VXBjbv0lurNFRWwTo2YpBxmzSkbLZH2e4Ex4hxx7JNaiSgke5K0fQCVKnhQAIYHo0Hz0LU6rn2nSw==",
        "academy_builds": b"gAAAAABrNnSVZFdNvWfowxnu0oY10-5kXBtQKv0vO6J_mw8iDHenZkXflU1nxDE8odGsvSYhzYjRC9hAhsVmQ9ZhQ5QVcSwcDg==",
        "academy_matchups": b"gAAAAABrNnSVx2iGmDWzun5qb7DtUv9tIhi9YiXFSazYPWVDD1szXhRtvT4r3jOmNtreb2j-jz2LglCHf2uOV-ESQZEuMZQZvw==",
        "academy_trends_7d": b"gAAAAABrNnSVfpJfn9EKb7d-sR_4szWlyro4bDjDf1Bt0lfKTFFijBu55aD2noCsbO1H79i7L5-H7Y1sf2LKGzG_bckrfx108A==",
        "academy_trends_15d": b"gAAAAABrNnSVlGvGoAFadL99Z6qZ7YNeV5DGnSUq1_Q4vivkCdrWVPRYPTkazgCT3CVc5NicPj5sHH_3j-WkCFbuU7gqWx-RbA==",
        "academy_trends_30d": b"gAAAAABrNnSVsmV7bE3V5dSEAeRhTnBYqFN9XHimSUNYzVkkxB6LWWrdiqzNJMP8nMG14gKrhHvGtU4Ss6Yz5mjIDFfFWPRpAw==",
        "academy_recommended_form": b"gAAAAABrNnSVIbY9JwOsZ1cpi7quJE-TL3eKzJ-WvQrN4us4ktoMwMdS1Avs10h8uaoIDmSFf0NDIF6cdGR38kSRa4PvSrUwNQ==",
        "academy_patch_notes_form": b"gAAAAABrNnSVWVyMbRLetIwO9AcAdbRd1ZljYGBiWK7P4YVEd6csw3LZFtKYOCVx0uGWfjDjuGciwW8Wv_LEUuBWiRSO5tyqXA==",
        "academy_posts_object": b"gAAAAABrNnSVRAHTgCY3jUjQSM22AwV5qsf2QBIjTfJUSyeer8K22Z3dV5ilOkokFbNJcocTtWlYadKNndMveF-FiknCxIMSbw==",
        "academy_catalog_object": b"gAAAAABrNnSVLeyTvTUYlcAHnoc2I88TOO5YFRd4HBTT8xgC-QRA5oYIk-Ctkek082vdb1lHEnBd0tysmhOLkp8jySNli64EOw==",
        "hero_list": b"gAAAAABrNnSVakrVKlivkOYr9TFDzUEAjGyrlwN-0-XOaXklmQGYG82nM-VmyKu6lQnuoAVJn-iyMmVYySJmNv8d98crANZhXQ==",
        "hero_skill_combos": b"gAAAAABrNnSVvTGOEGiacTyj29Ak26ldczUOOFCjWOjmW6VLUrg-dmPLLz1dIKa0FfSJpeKweUVCZP--KnlkSgx9oc_FDcIAUA==",
        "hero_skill_combos_object": b"gAAAAABrNnSVbFZnIXHKl5FjRzJhY_jAgwdVwVg2_mFOjdwNjyu83JWnq1cKK4ztjQcrVNwXtwChbZotXQw2UCZG4VTnFYcHoQ==",
        "hero_wallpapers": b"gAAAAABrNnSVeV9BNONeDnQ9Gnq-hJYHEZ-uls48-TWX6RWbggfAnJpyxtyqlC1HIIF-7K-_1ebofzbaWAvKpAULfjmhmWUfMQ==",
        "hero_wallpaper_channel": b"gAAAAABrNnSVWWQg8MGYS-BYZENE6Jj31Psu6sb8FYjSQsfHnVDn1AkA2AZmKgWW5BmC1NJrKSg7x9G3wpWnSh4t8IoEAEGAlg==",
        "hero_stats_1d": b"gAAAAABrNnSVw24bA9znF440SeR8-xmV3dRkdtzKoOUkCS_TNhAGUBwWM6kMcxWBU81OrarcqSChqWgXt0LI4LIBee2dhJZnsQ==",
        "hero_stats_3d": b"gAAAAABrNnSVVuA3KKzxQ9cxuswcuJZJgNbRwa1Mgcvq2C713EvAPypbsRST89v4h3Dc5vAi1Ty208mlT9oiyhZfXVqh4AafEA==",
        "hero_stats_7d": b"gAAAAABrNnSVJJisw5VQ48ZNeQ4ZLh-I0gx6jL7zi5pw3Z1X8VFzzEwKnpV4VVe-q5gV3KuPIxkGUl9E7Woi-FsGxLgitd-KhQ==",
        "hero_stats_15d": b"gAAAAABrNnSVCwLhQUJUfa8H3u443xWsl_whcPHNCsfboDJlWX8ECxCa-gmHRBCah36d5ekDet9R908mcgEaAguR0b9fP8rGRQ==",
        "hero_stats_30d": b"gAAAAABrNnSVnpvB7MmSpLDXRwkDZyh5DRfGRLVI7l9NmaajBuBqXx0Q19ZrWIMZ7IR8tEkETXpNWIDAkQHIWnHnAxjEIkQBzg==",
        "hero_trends_7d": b"gAAAAABrNnSVHxTKwdMFDbJy-CwHfKqJOVSsDVsSrtl_cUfZs-zvia2DCYtx60JkW8Tr5s4Fdr5s4EX8g9Coshv8ri73wmw_ww==",
        "hero_trends_15d": b"gAAAAABrNnSVLY6QfhzBNrdw6yMJlttrodaQMmYyhutroyU0Xu575E7DlFQOhCD8kls4Q6CVcHzrn5RMXjtBTncLQyJ8GCk6pQ==",
        "hero_trends_30d": b"gAAAAABrNnSV8wv7WauFrmj07G-gR1PzwQMMqZK6MNEwrDDwzGpywIi5EzrwCSS_Hs4-jDy_bNYt_QUhxjPEa4sQh29L2TGE8A==",
        "user_info_activity": b"gAAAAABrNnSV3OmfsgViwQTbAAHtaBvVGzU7IsclcQFvdlmHDlhb1UBHVHwLYjx6VQ6pQVWm8dkh6o1UMhQJLZWNP91dU-kLDg==",
        "user_info_app": b"gAAAAABrNnSVrzPhDPh4nPQm-gE2pdDecDYtPFlKj4JPlzAwyEdFXulEQs7MlAnuH367YTJumv9mKpQ1wfV23XDhEkFOc1mRhg==",
        "auth_send_code": b"gAAAAABrNnSVqeV0X9cnNPu62ptESYLk7HNH3GmJ3bIW5p-UlnJbWuQ_AWnhjlSNSPG8gXuj-hbeYwzdsf2T1h8Pqrggm_hnjA==",
        "auth_login": b"gAAAAABrNnSVIjAg3k9VEbEYdfjkfpCJBzKqdvzL4Q7OTzQQPT1hp7EcxSVjNSUHJA5imr7qfxDfVNQ9EONindOCpU5-uHBRyQ==",
        "auth_logout": b"gAAAAABrNnSVBnrdhXTOVyqwC4v5LexNDdBpXguFIPVCMi8j0_p61BxUXufWDPUmHQIG6_oaI_mqxu4TR6mAzVQTwT4DUW6LFw==",
        "user_info": b"gAAAAABrNnSVd2ANTxmNMtG11opMF6Esx0VzfLYt15nNMdCVmHv5znUDYoLx0n7XbQiAHxHdKD5jgwoNFjLKZ87v9tHHVfznL-umiw-7hOWiflvBZ4Ec0Ro=",
        "user_stats": b"gAAAAABrNnSVlED30NxrxC3PHX4CBpIlLrNQJ-B9sKBryHzcbp6IqY26CPrwe-x3qC_Zg--zWYyHIukXdmmiyM5-Q2ZdZD_-_fDwiQxjz9kao_C8TIyHAoc=",
        "user_privacy": b"gAAAAABrNnSVV6G7hybGYavw52zfo0OwIDQ5ylaezPCknXnWixY-Sk3sOBClKaPMbK2Vg09L8_M03UHVIuTtZ43XICXlnaM4fGAptoRPzxVCZnRmq_JVigo=",
        "user_seasons": b"gAAAAABrNnSVj4UqdjXCYc0s1FAXFnlk3ZXpq7ndUu3-UkCul1g3ik4KlRB6B5FoffBNVMXQ3MOpAuj7BEKs9o14LohUaEEOzdBzGTCRaFDdoZ_KXD8g_SM=",
        "user_recent_matches": b"gAAAAABrNnSVduLfLQQOxli6I4WHJ4lIrF9bLM_X092YeaIXbxtlSKr_Ja_Ydh7XH-_FvEv0CVqseUPB0ZQ4Q4pa58BzZzefM9vHxA7Tk3tZKcTl8nqluU8=",
        "user_match": b"gAAAAABrNnSV5jbyZFB4e38xIdSmBjmu5H13J83CuOyOc0-bGdQZNgTWuOJK2CyDu6Yk-0mXal2Q-zQMwrBBM6fzgWV13EuwpMEY1rK9gHL0FHvzzi7dnwM=",
        "user_frequent_heroes": b"gAAAAABrNnSVkHwvb8rIFcZaeSNDtgeUQQfMUeEE203q2SCP5gZvV9tXcalGlBnDZjnXlPGA8iEocytR016S8P1EUau3huG_Pzh3hhXMVh1rhbuGW404LLg=",
        "user_hero_matches": b"gAAAAABrNnSVQ-nkOVdP_9zZQrxwXRWwrF28jvC21IiTkc-4iOmGyS2P4VhMqlZ0RuvZ3xbzbJvuWk4JIO6ku-5ZEjKC_sETFmbarRDZHuqiq-Yjm46PFts=",
        "user_friends": b"gAAAAABrNnSVmK-hFALZtStkuORqszrT0183HcLm4TOA5O-DBPAwDCmVVwmlB1A4-KOCk5FazYO_q8ET_JDicOqkMN38Og-Bnl4VkU_YBnLJt_81NhCTFic=",
        "ip_lookup": b"gAAAAABrNnSVWzmH3xStaFP0uVV4JBmDoFSlhZdV215wNGXl_Tw4cHo4sXWnPBUYlisAjs8bYY08tCVUoMnfHbsXFYImf-T4pQ==",
        "news": b'gAAAAABrNnSVhw-EAVnMXyKUAVZdhMhxWgaqUbmv95_DfUVRTxrQVl-vsrVihwXM_H3O6V7gEch5nBoWv_-Jjyh04Os_DWmL7w==',
        "news_object": b'gAAAAABrNnSV70J1NknmbDNOeoACx1tYRYOBReNQDBu1lvx_v4O9hF2t7B1SjMIvtWVEIpdI5x-fjnkzEBQqX8919OJlEhTfRw==',
        "news_channel_for_you": b'gAAAAABrNnSVF6eg9Klhk0DyYe9bNItX50EHgaEv4ru02L1v0g2kWckfLp_N3lJJ_k-N3DbuzsxAkyy1Pov0m07m8YjsowioLg==',
        "news_channel_patch": b'gAAAAABrNnSVu7aiCd--jPrr_JkPgPdCP1wumqytKlUKovGtl8fCAmosmhGF2kocLsoCahqnjXqriDs1p6vfbcnpJCqhtG2Dmw==',
        "news_channel_events": b'gAAAAABrNnSV-7dA5iVaqbXY2mwI-YvDWOEtAqaZgCzimzoSMWDrqRvxRX0DNDSsdMibpiQ9enNbUkMCy8FZWNf6R9GckUoSyg==',
        "news_channel_esports": b'gAAAAABrNnSVC2WAvfh0_aS8cvFR42p2WM0yvwZmtneXaR8zl2th3Eo4aTxD4bNOMejzbTQRankB9mi0zjHUc4tfvSpcftU89Q==',
        "news_channel_bulletin": b'gAAAAABrNnSV_BXkF6hdMgK30OJRcA_1XFaiXShF_J3GzH-x_KlfXRubgnz9QOK9a8QOxteUJ5bhexlET8eMRpt1TondeaYH9A==',
        # The lore site's API (hero stories, regions, collections), a different host from the content source.
        "lore_base": b'gAAAAABrNnSV-q7SlTdsdmAiWCpCYqnIgwEKT4gnoActiBmAsKvzwSwSUPmvXlcqHWpWqbUGPtPvX3CrjXlLv-U7wdnPhf81i_-OQY-zQnvDDeHVIIOj9Wce6w-7uIbS2u5aRrioqolW',
        # The official site's video page (five channels) and fan art page (five channels), in the news source, and its
        # home page banners (their own object in the same source).
        "video_channel_for_you": b'gAAAAABrNnSVJbbLVXTHO9Tkq4xRSaOO2CsIuRPJZASmMosrGPxmSic47z72sFxTCprcxzhec8AuLZKTxfRxoB8F3sgZBSYDAw==',
        "video_channel_hot": b'gAAAAABrNnSVgLJADzKpKpbpZYrVxPsrJU-hDcXDcHWNFYh7htcpXwUyPCTjhhemTbtc2Dv3SXM1pLZUeh8s3qTCXCH0SYrkQw==',
        "video_channel_heroes": b'gAAAAABrNnSV277cGXFBxH39gLe2E9qSK_4jkePWeMa4eSZfLyf2gYGn144cNTRHGg0tkdp0U_My1HHUhjJ_HzMhO8mY5XiGJQ==',
        "video_channel_patch": b'gAAAAABrNnSV5ziYwwbe696VvJjaHPJCV3DrVbab5Z17G6igL9qYpylU57vCqiPDxoraMtaQsChKJ2_sG3VgVjf634zfd5PH-Q==',
        "video_channel_skins": b'gAAAAABrNnSV-Ol4jGkicnVfZMOoTTJpYwEhFaFl_KdAc-36CdRh38euVNcJegWtUdRRa0xPFh3rBBft7AGTkYn0vWfkFysT1w==',
        "fan_art_channel_new": b'gAAAAABrNnSVAjmtyKBcJgD0c4yQ-2rreLJRrB9N3HuUS2AhOG_q3Ezih8a_-Puz3txq0TCGViHHbKH6wdYp2_ROXsZ7jkNnrQ==',
        "fan_art_channel_illustration": b'gAAAAABrNnSVikeatSCMJ6cB68k9SQIrcjg_eWBTAcDohJffWb6U0mkxsRgKUxs9JSCwrlXhFdcIn_-GZqZw0v6CwaKzv_mHjA==',
        "fan_art_channel_design": b'gAAAAABrNnSVnDIyU-eeQIboL4UpdqIM5Kql8w6gdSUfllQrEghqCgHTBUKiNJI9YdRVdBQCAjoqUxntktqbtRwZ1qOHqGwaaA==',
        "fan_art_channel_comics": b'gAAAAABrNnSVYqVW1a_OezwjNPiB8U0xWtNGVE2zZDajYySJWZCYpc3eQGpfEQolhX7E4sIpZY9qGXv3mszq-DH3d8UqlZ9d1w==',
        "fan_art_channel_fun_corner": b'gAAAAABrNnSVdU_v3MpEZanF1hmSh4WYgovLKCGvol8rQV-nS49LEBYFeYS3kfR_XyESaC9ztxzIvhsRKZ7SVFuaPKjJFmif6Q==',
        "banner_object": b'gAAAAABrNnSVLAV0W4l9SlD-PvKgm3j6MeVEXQ5C4uC-Uj1vJa2sORws03Xb9Gh0r87H_yGaEPT2wrD8mvWTD9V03gHAyIGmmw==',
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
        b"gAAAAABrNnSVAf30FGLqZDK0dkJuEGIDu68AmHuGtxiHUhMSCbOryflHhsf5WAdlCzri5yfbHW1mW2PizM9u4suOJ28NuBc7re0fIkL2-lse8CIUY9YsWp4="
    )
    ESPORTS_PH_KEY = (
        b"gAAAAABrNnSV-wZ-cOji3rT_MmnG3CXQeI9KmFTEu8OaiAi7TPpo1W37zcDC7F6ibUipK6ousfyLCEaBlgZW-pGsJWAF83WHUVnraCKLuJ-B1K0TSNNAxC8="
    )

    ESPORTS_MY_KEY = (
        b"gAAAAABrNnSVsfP1iN_GrAwQUGeeBFI5semkoW6h4zbstAKZdh8JzIP1A3uWWJHF9Y7wc7MZFp2YfeKd5M4jWtIi8Tr3d76V8y3UM5eF4WoGgkx_H_EjF9j5BQ2AGFM3MhLYP68JAYxs"
    )
    ESPORTS_KH_KEY = (
        b"gAAAAABrNnSVbcpOu4sATnAmPhz-a9JwEgyNs_9ZipI7OrecDT6B8Evwe7O6_mf_VcO80kT-Y0rtXIlmKiB1513_OvwhxcyYWwlivb188bYZY7rvQ9jd74U="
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
