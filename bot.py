import asyncio
import json
import os
import random
import sys
from datetime import datetime
from typing import Optional

import aiohttp
import discord
from discord import app_commands
from discord.ext import commands, tasks

TOKEN = os.getenv("MTU4Nzg5OTg1NDE0MTc4NDE2OQ.GOnby3.vcKQ5uP_9RXoiJM3DnguzDrc_D01Xil4htRLfU", "").strip()


PLIK_BAZY = "baza_rp_setup.json"

EMOTKA_AKTYWNY = "🟢"
EMOTKA_NIEAKTYWNY = "🔴"
EMOTKA_KROPKA = "🟣"

SLOWA_ADMIN = [
    "owner", "co-owner", "zastępca", "zastepca", "zarząd", "zarzad",
    "head", "staff", "technik", "dev", "opiekun", "opk",
    "admin", "administrator", "adm", "mod", "moderator",
    "helper", "support", "sup", "trial", "kierownik", "dyrektor",
    "właściciel", "wlasciciel", "prowadzący", "prowadzacy",
]

SLOWA_WYKLUCZONE = [
    "cywil", "obywatel", "blacklista", "blacklist", "ban", "mute",
    "zweryfikowany", "niezweryfikowany", "gracz", "member", "user", "bot",
]

OBSADA_LOCK = asyncio.Lock()


def wczytaj_baze() -> dict:
    domyslna = {
        "zweryfikowani": {},
        "role_weryfikacji": {},
        "przedzialki_role": [],
        "obsada_role": [],
        "obsada_wykluczone": [],
        "obsada_kanal": None,
        "obsada_wiadomosci": [],
    }
    if not os.path.exists(PLIK_BAZY):
        return domyslna
    try:
        with open(PLIK_BAZY, "r", encoding="utf-8") as f:
            dane = json.load(f)
        if not isinstance(dane, dict):
            raise ValueError("Baza nie jest obiektem JSON")
        for k, v in domyslna.items():
            if k not in dane:
                dane[k] = v
        return dane
    except Exception as e:
        backup_nazwa = f"{PLIK_BAZY}.bak"
        try:
            os.replace(PLIK_BAZY, backup_nazwa)
            print(f"[BAZA] Uszkodzony plik przeniesiono do {backup_nazwa}: {e}")
        except Exception:
            print(f"[BAZA] Błąd odczytu bazy: {e}")
        return domyslna


def zapisz_baze(dane: dict) -> None:
    tmp_plik = f"{PLIK_BAZY}.tmp"
    with open(tmp_plik, "w", encoding="utf-8") as f:
        json.dump(dane, f, ensure_ascii=False, indent=2)
    os.replace(tmp_plik, PLIK_BAZY)


baza = wczytaj_baze()


def czy_rola_administracyjna(rola: discord.Role) -> bool:
    if rola.is_default() or rola.managed:
        return False
    nazwa = rola.name.lower()
    if any(wykl in nazwa for wykl in SLOWA_WYKLUCZONE):
        return False
    return any(slowo in nazwa for slowo in SLOWA_ADMIN)


def pobierz_role_do_obsady(guild: discord.Guild) -> list[int]:
    przedzialki_ids = {int(x) for x in baza.get("przedzialki_role", []) if str(x).isdigit()}
    wykluczone_ids = {int(x) for x in baza.get("obsada_wykluczone", []) if str(x).isdigit()}
    zapisane_ids = [int(x) for x in baza.get("obsada_role", []) if str(x).isdigit()]

    if not zapisane_ids:
        wykryte = [
            r.id
            for r in guild.roles
            if r.id not in przedzialki_ids
            and r.id not in wykluczone_ids
            and czy_rola_administracyjna(r)
        ]
        baza["obsada_role"] = wykryte
        zapisz_baze(baza)
        return wykryte

    return [rid for rid in zapisane_ids if rid not in przedzialki_ids]


def podziel_na_wiadomosci(linie: list[str], limit: int = 1950) -> list[str]:
    czesci: list[str] = []
    aktualna = ""

    for linia in linie:
        if len(linia) > limit:
            if aktualna.strip():
                czesci.append(aktualna.strip())
                aktualna = ""
            tokeny = linia.split(" ")
            chunk = ""
            for token in tokeny:
                kandydat_token = f"{chunk} {token}".strip() if chunk else token
                if len(kandydat_token) > limit:
                    if chunk:
                        czesci.append(chunk)
                    chunk = token[:limit]
                else:
                    chunk = kandydat_token
            if chunk:
                czesci.append(chunk)
            continue

        kandydat = f"{aktualna}\n{linia}" if aktualna else linia
        if len(kandydat) > limit:
            if aktualna.strip():
                czesci.append(aktualna.strip())
            aktualna = linia
        else:
            aktualna = kandydat

    if aktualna.strip():
        czesci.append(aktualna.strip())

    return czesci or ["Brak danych do wyświetlenia."]


def generuj_czesci_obsady(guild: discord.Guild) -> list[str]:
    przedzialki_ids = [int(x) for x in baza.get("przedzialki_role", []) if str(x).isdigit()]
    obsada_ids = set(pobierz_role_do_obsady(guild))

    przedzialki = [r for r in guild.roles if r.id in przedzialki_ids and not r.is_default()]
    przedzialki.sort(key=lambda r: r.position, reverse=True)

    role_zwykle = [
        r
        for r in guild.roles
        if r.id in obsada_ids and not r.is_default() and r.id not in przedzialki_ids
    ]
    role_zwykle.sort(key=lambda r: r.position, reverse=True)

    linie: list[str] = ["**OBSADA ADMIN**", "", "\u200b", ""]

    if not przedzialki:
        if not role_zwykle:
            linie.append(f"{EMOTKA_KROPKA} Brak ról w obsadzie.")
            return podziel_na_wiadomosci(linie)
        for rola in role_zwykle:
            linie.append(rola.mention)
            if rola.members:
                for member in rola.members:
                    status_txt = (
                        f"{EMOTKA_AKTYWNY} (Aktywny/a)"
                        if member.status != discord.Status.offline
                        else f"{EMOTKA_NIEAKTYWNY} (Nieaktywny/a)"
                    )
                    linie.append(f"{EMOTKA_KROPKA} {member.mention} {status_txt}")
            else:
                linie.append(f"{EMOTKA_KROPKA} Brak")
            linie.append("")
        return podziel_na_wiadomosci(linie)

    for idx, przedzial in enumerate(przedzialki):
        gorna_granica = przedzial.position
        dolna_granica = przedzialki[idx + 1].position if idx + 1 < len(przedzialki) else -1

        linie.append(przedzial.mention)
        linie.extend(["", "\u200b", ""])

        role_w_sekcji = [r for r in role_zwykle if dolna_granica < r.position < gorna_granica]

        if not role_w_sekcji:
            linie.append(f"{EMOTKA_KROPKA} Brak ról")
            linie.append("")
            continue

        for rola in role_w_sekcji:
            linie.append(rola.mention)
            if rola.members:
                for member in rola.members:
                    status_txt = (
                        f"{EMOTKA_AKTYWNY} (Aktywny/a)"
                        if member.status != discord.Status.offline
                        else f"{EMOTKA_NIEAKTYWNY} (Nieaktywny/a)"
                    )
                    linie.append(f"{EMOTKA_KROPKA} {member.mention} {status_txt}")
            else:
                linie.append(f"{EMOTKA_KROPKA} Brak")
            linie.append("")

    return podziel_na_wiadomosci(linie)


async def wyslij_czesci_obsady(kanal: discord.TextChannel, czesci: list[str]) -> list[int]:
    msg_ids: list[int] = []
    for i, tresc in enumerate(czesci, start=1):
        try:
            msg = await kanal.send(content=tresc, allowed_mentions=discord.AllowedMentions.none())
            msg_ids.append(msg.id)
        except discord.HTTPException as e:
            print(f"[OBSADA] Błąd wysyłania części {i}/{len(czesci)}: {e}")
    return msg_ids


async def zaktualizuj_wiadomosci_obsady(bot_client: commands.Bot) -> None:
    async with OBSADA_LOCK:
        kanal_id = baza.get("obsada_kanal")
        msg_ids = list(baza.get("obsada_wiadomosci", []))
        if not kanal_id or not msg_ids:
            return

        kanal = bot_client.get_channel(int(kanal_id))
        if not isinstance(kanal, discord.TextChannel) or not kanal.guild:
            return

        czesci = generuj_czesci_obsady(kanal.guild)

        if len(czesci) != len(msg_ids):
            nowe_ids = await wyslij_czesci_obsady(kanal, czesci)
            if not nowe_ids:
                return
            baza["obsada_wiadomosci"] = nowe_ids
            zapisz_baze(baza)
            for old_id in msg_ids:
                try:
                    old_msg = await kanal.fetch_message(int(old_id))
                    await old_msg.delete()
                except discord.HTTPException as e:
                    print(f"[OBSADA] Nie udało się usunąć starej wiadomości {old_id}: {e}")
            return

        for msg_id, tresc in zip(msg_ids, czesci):
            try:
                msg = await kanal.fetch_message(int(msg_id))
                await msg.edit(content=tresc, allowed_mentions=discord.AllowedMentions.none())
            except discord.HTTPException as e:
                print(f"[OBSADA] Błąd edycji wiadomości {msg_id}: {e}")


def pobierz_role_weryfikacji(guild: Optional[discord.Guild], channel_id: Optional[int] = None) -> Optional[discord.Role]:
    if not guild:
        return None
    role_map = baza.get("role_weryfikacji", {})
    rola_id = None
    if channel_id and f"channel:{channel_id}" in role_map:
        rola_id = role_map[f"channel:{channel_id}"]
    elif f"guild:{guild.id}" in role_map:
        rola_id = role_map[f"guild:{guild.id}"]
    return guild.get_role(int(rola_id)) if rola_id else None


class VerifyCodeModal(discord.ui.Modal, title="Weryfikacja konta Roblox"):
    nick_roblox = discord.ui.TextInput(
        label="Twój dokładny nick z Roblox",
        placeholder="Np. JanKowalski",
        max_length=50,
        required=True,
    )

    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer(thinking=True, ephemeral=True)
        nick = self.nick_roblox.value.strip()
        kod = f"RP-{random.randint(1000, 9999)}"

        embed = discord.Embed(
            title="🔗 Weryfikacja konta Roblox",
            description=(
                f"Aby zweryfikować konto **{nick}**:\n\n"
                f"1️⃣ Skopiuj kod:\n```{kod}```\n"
                f"2️⃣ Wklej go do **Bio / About** na swoim profilu Roblox.\n"
                f"3️⃣ Zapisz profil i kliknij **Sprawdź weryfikację**."
            ),
            color=discord.Color.blue(),
            timestamp=datetime.now(),
        )
        view = VerifyCheckActionView(interaction.user.id, nick, kod, interaction.channel_id)
        await interaction.followup.send(embed=embed, view=view, ephemeral=True)


class VerifyCheckActionView(discord.ui.View):
    def __init__(self, discord_id: int, roblox_nick: str, kod: str, channel_id: Optional[int] = None):
        super().__init__(timeout=600)
        self.discord_id = discord_id
        self.roblox_nick = roblox_nick
        self.kod = kod
        self.channel_id = channel_id

    @discord.ui.button(label="✅ Sprawdź weryfikację", style=discord.ButtonStyle.green)
    async def check_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != self.discord_id:
            await interaction.response.send_message("❌ To nie Twój panel!", ephemeral=True)
            return

        await interaction.response.defer(thinking=True, ephemeral=True)

        try:
            async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=10)) as session:
                async with session.post(
                    "https://users.roblox.com/v1/usernames/users",
                    json={"usernames": [self.roblox_nick], "excludeBannedUsers": False},
                ) as resp:
                    data = await resp.json()
                    if not data.get("data"):
                        await interaction.followup.send(
                            f"❌ Nie znaleziono konta `{self.roblox_nick}` na Robloxie!", ephemeral=True
                        )
                        return
                    user_id = data["data"][0]["id"]

                async with session.get(f"https://users.roblox.com/v1/users/{user_id}") as resp:
                    user_data = await resp.json()
                    opis = user_data.get("description", "") or ""
        except Exception:
            await interaction.followup.send("❌ Błąd połączenia z Roblox API. Spróbuj ponownie.", ephemeral=True)
            return

        if self.kod in opis:
            baza["zweryfikowani"][str(self.discord_id)] = self.roblox_nick
            zapisz_baze(baza)

            info_roli = ""
            if interaction.guild and isinstance(interaction.user, discord.Member):
                rola = pobierz_role_weryfikacji(interaction.guild, self.channel_id or interaction.channel_id)
                if rola:
                    try:
                        await interaction.user.add_roles(rola, reason="Weryfikacja Roblox")
                        info_roli = f"\nNadano rolę: {rola.mention}"
                    except discord.Forbidden:
                        info_roli = f"\n⚠️ Przesuń rolę bota wyżej niż {rola.mention}!"
                else:
                    info_roli = "\n⚠️ Nie ustawiono roli weryfikacji."

            await interaction.followup.send(
                f"✅ Zweryfikowano pomyślnie jako **{self.roblox_nick}**!{info_roli}",
                ephemeral=True,
            )
        else:
            await interaction.followup.send(
                f"❌ Nie znaleziono kodu `{self.kod}` w Bio profilu `{self.roblox_nick}`.",
                ephemeral=True,
            )


class VerifyPanelView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="Zweryfikuj się", style=discord.ButtonStyle.green, custom_id="rp_verify_btn")
    async def zweryfikuj_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(VerifyCodeModal())


class SetupBot(commands.Bot):
    def __init__(self):
        intents = discord.Intents.default()
        intents.guilds = True
        intents.members = True
        intents.presences = True
        intents.message_content = True
        super().__init__(command_prefix="!", intents=intents)

    async def setup_hook(self):
        self.add_view(VerifyPanelView())
        try:
            await self.tree.sync()
            print(f"[SETUP] Zsynchronizowano komendy dla {self.user}")
        except discord.HTTPException as e:
            print(f"[SETUP] Błąd synchronizacji komend: {e}")

    async def on_ready(self):
        await self.change_presence(activity=discord.Activity(type=discord.ActivityType.playing, name="Serwer RP"))
        if not self.odswiez_obsade.is_running():
            self.odswiez_obsade.start()
        print(f"[SETUP] Bot online jako {self.user}!")

    @tasks.loop(seconds=60)
    async def odswiez_obsade(self):
        await zaktualizuj_wiadomosci_obsady(self)


bot = SetupBot()


async def znajdz_lub_utworz_role(
    guild: discord.Guild,
    nazwa: str,
    kolor: discord.Color,
    hoist: bool = True,
    uprawnienia: Optional[discord.Permissions] = None,
) -> discord.Role:
    istniejaca = discord.utils.get(guild.roles, name=nazwa)
    if istniejaca:
        return istniejaca
    return await guild.create_role(
        name=nazwa,
        color=kolor,
        hoist=hoist,
        permissions=uprawnienia or discord.Permissions.none(),
        reason="Konfiguracja serwera RP (/server)",
    )


async def znajdz_lub_utworz_kategorie(
    guild: discord.Guild,
    nazwa: str,
    overwrites: dict[discord.Role | discord.Member, discord.PermissionOverwrite],
) -> discord.CategoryChannel:
    istniejaca = discord.utils.get(guild.categories, name=nazwa)
    if istniejaca:
        await istniejaca.edit(overwrites=overwrites)
        return istniejaca
    return await guild.create_category(
        name=nazwa,
        overwrites=overwrites,
        reason="Konfiguracja serwera RP (/server)",
    )


@bot.tree.command(name="server", description="Buduje serwer RP wraz z systemami weryfikacji i obsady")
@app_commands.describe(nazwa_serwera="Opcjonalnie: nowa nazwa serwera")
async def server_cmd(interaction: discord.Interaction, nazwa_serwera: Optional[str] = None):
    if not interaction.guild or not isinstance(interaction.user, discord.Member):
        return
    if not interaction.user.guild_permissions.administrator:
        await interaction.response.send_message("❌ Tylko Administrator może użyć `/server`!", ephemeral=True)
        return

    await interaction.response.defer(thinking=True, ephemeral=True)
    guild = interaction.guild
    everyone = guild.default_role

    try:
        if nazwa_serwera:
            await guild.edit(name=nazwa_serwera)

        p_zarzad = await znajdz_lub_utworz_role(guild, "━━ ZARZĄD ━━", discord.Color.dark_grey(), hoist=False)
        p_admin = await znajdz_lub_utworz_role(guild, "━━ ADMINISTRACJA ━━", discord.Color.dark_grey(), hoist=False)
        p_frakcje = await znajdz_lub_utworz_role(guild, "━━ FRAKCJE RP ━━", discord.Color.dark_grey(), hoist=False)
        p_gracze = await znajdz_lub_utworz_role(guild, "━━ OBYWATELE ━━", discord.Color.dark_grey(), hoist=False)

        r_zarzad = await znajdz_lub_utworz_role(
            guild, "Zarząd Główny", discord.Color.dark_red(),
            uprawnienia=discord.Permissions(administrator=True),
        )
        r_admin = await znajdz_lub_utworz_role(
            guild, "Administrator", discord.Color.red(),
            uprawnienia=discord.Permissions(
                manage_messages=True, kick_members=True, ban_members=True,
                moderate_members=True, mute_members=True, move_members=True, view_audit_log=True,
            ),
        )
        r_mod = await znajdz_lub_utworz_role(
            guild, "Moderator", discord.Color.orange(),
            uprawnienia=discord.Permissions(manage_messages=True, moderate_members=True, mute_members=True),
        )
        r_policja = await znajdz_lub_utworz_role(guild, "Policja", discord.Color.blue())
        r_ems = await znajdz_lub_utworz_role(guild, "EMS", discord.Color.teal())
        r_mechanik = await znajdz_lub_utworz_role(guild, "Mechanik", discord.Color.gold())
        r_zweryfikowany = await znajdz_lub_utworz_role(guild, "Zweryfikowany", discord.Color.green(), hoist=False)
        r_cywil = await znajdz_lub_utworz_role(guild, "Cywil", discord.Color.light_grey())

        baza["przedzialki_role"] = [p_zarzad.id, p_admin.id, p_frakcje.id, p_gracze.id]
        baza["obsada_role"] = [r_zarzad.id, r_admin.id, r_mod.id]
        baza["obsada_wykluczone"] = []

        info_perm = {
            everyone: discord.PermissionOverwrite(view_channel=True, send_messages=False, add_reactions=False),
            r_zarzad: discord.PermissionOverwrite(view_channel=True, send_messages=True, manage_messages=True),
            r_admin: discord.PermissionOverwrite(view_channel=True, send_messages=True, manage_messages=True),
        }
        verify_perm = {
            everyone: discord.PermissionOverwrite(view_channel=True, send_messages=False),
            r_zweryfikowany: discord.PermissionOverwrite(view_channel=False),
            r_zarzad: discord.PermissionOverwrite(view_channel=True, send_messages=True),
            r_admin: discord.PermissionOverwrite(view_channel=True, send_messages=True),
        }
        rp_perm = {
            everyone: discord.PermissionOverwrite(view_channel=False),
            r_zweryfikowany: discord.PermissionOverwrite(view_channel=True, send_messages=True, read_message_history=True),
            r_cywil: discord.PermissionOverwrite(view_channel=True, send_messages=True, read_message_history=True),
            r_policja: discord.PermissionOverwrite(view_channel=True, send_messages=True, read_message_history=True),
            r_ems: discord.PermissionOverwrite(view_channel=True, send_messages=True, read_message_history=True),
            r_mechanik: discord.PermissionOverwrite(view_channel=True, send_messages=True, read_message_history=True),
            r_mod: discord.PermissionOverwrite(view_channel=True, send_messages=True, manage_messages=True),
            r_admin: discord.PermissionOverwrite(view_channel=True, send_messages=True, manage_messages=True),
            r_zarzad: discord.
