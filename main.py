import os
import re
from datetime import datetime
import discord
from discord import app_commands
from discord.ext import commands

# ================= НАСТРОЙКИ =================
TOKEN = os.environ.get("DISCORD_TOKEN") or "MTU4Mzc3MDM3OTMxNzU0NzA4MA.GBaWWd.FL9SFp44pWZ3DNH_vipOlrv-4VWcBumDMAUJO0"
APPLY_CHANNEL_ID = 1583777429825261598    # Канал с панелью подачи
REVIEW_CHANNEL_ID = 1583922956751470602   # Канал, куда приходят заявки
BANNER_PATH = "banner.png"                # Баннер для панели заявок (необязательно)
LOGO_PATH = "logo.png"                    # Логотип для приветствия в ЛС (необязательно)
APPLICATIONS_OPEN = True                  # False — закрыть набор

STAFF_ROLE_IDS = {
    1510033649326882887,
    1510033642670260284,
    1510033636098048141,
}

RULES_TEXT = """## Путь в семью начинается здесь!
• Заявки в семью принимаются по правилам сервера **Majestic RP**. Уведомление о решении отправляется в ЛС.
• Внимательно прочитайте **ВСЕ ВОПРОСЫ** при подаче заявки. Неполные заявки отклоняются.

**Срок рассмотрения заявки:** от 2 до 7 дней.
**Важно:** если у вас нет скиллов / подходящих откатов — заявка будет **ОТКЛОНЕНА**.

**Дополнительные правила к подаче заявки:**
• Откаты с GG — не более 1 недели назад (не менее 5 минут).
• Откаты с МП (ВЗЗ, МСЛ, Capt) — не более 60 дней назад.
• Откаты не в виде мувика/нарезки.
• Откаты должны быть с сайги и со спешик/тяжки (минимум 2 отката).
• Любое нарушение условий — заявка **ОТКЛОНЕНА**.

• Подать заявку можно только при открытом наборе. Если не выходит — набор закрыт.
"""

WELCOME_TITLE = "Rexsize"
WELCOME_LINKS = [
    ("✈️", "https://t.me/your_family"),
    ("💬", "https://discord.gg/your_invite"),
    ("▶️", "https://www.youtube.com/@your_channel"),
]
# =============================================

intents = discord.Intents.default()
intents.members = True
intents.message_content = True


def has_staff_role(interaction: discord.Interaction) -> bool:
    if not interaction.guild or not isinstance(interaction.user, discord.Member):
        return False
    if interaction.user.guild_permissions.administrator:
        return True
    return any(role.id in STAFF_ROLE_IDS for role in interaction.user.roles)


class ApplicationModal(discord.ui.Modal):
    def __init__(self, app_type: str):
        super().__init__(title=f"Заявка — {app_type}")
        self.app_type = app_type

        self.nick_static = discord.ui.TextInput(
            label="Ваш ник в игре / статик",
            placeholder="Например: Ivan Ivanov / 12345",
            required=True,
            max_length=100,
        )
        self.name_age = discord.ui.TextInput(
            label="Имя / Возраст (Ирл)",
            placeholder="Например: Иван / 18",
            required=True,
            max_length=100,
        )
        self.otkat = discord.ui.TextInput(
            label="Откат гг",
            placeholder="Ссылка на YouTube / Imgur / Streamable",
            required=True,
            max_length=300,
        )
        self.goal = discord.ui.TextInput(
            label="Цель вступления",
            style=discord.TextStyle.paragraph,
            placeholder="Расскажите, зачем хотите к нам",
            required=True,
            max_length=500,
        )
        self.found_out = discord.ui.TextInput(
            label="Как узнали о семье",
            placeholder="От друзей / на сервере / TikTok",
            required=True,
            max_length=200,
        )

        for item in (self.nick_static, self.name_age, self.otkat, self.goal, self.found_out):
            self.add_item(item)

    async def on_submit(self, interaction: discord.Interaction):
        review_channel = interaction.guild.get_channel(REVIEW_CHANNEL_ID)
        if not review_channel:
            await interaction.response.send_message(
                "Ошибка: канал для заявок не найден.",
                ephemeral=True,
            )
            return

        embed = discord.Embed(
            title=f"Новая заявка ({self.app_type})",
            color=discord.Color.from_rgb(245, 245, 245),
            timestamp=datetime.now(),
        )
        embed.add_field(name="Ваш ник в игре / статик", value=f"```{self.nick_static.value}```", inline=False)
        embed.add_field(name="Имя / Возраст (Ирл)", value=f"```{self.name_age.value}```", inline=False)
        embed.add_field(name="Откат гг", value=self.otkat.value, inline=False)
        embed.add_field(name="Цель вступления", value=f"```{self.goal.value}```", inline=False)
        embed.add_field(name="Как узнали о семье", value=f"```{self.found_out.value}```", inline=False)
        embed.add_field(name="Пользователь", value=interaction.user.mention, inline=True)
        embed.add_field(name="Username", value=interaction.user.name, inline=True)
        embed.add_field(name="ID", value=str(interaction.user.id), inline=True)

        if interaction.user.display_avatar:
            embed.set_thumbnail(url=interaction.user.display_avatar.url)

        await review_channel.send(embed=embed, view=ReviewView(applicant_id=interaction.user.id))
        await interaction.response.send_message(
            "Заявка отправлена! Ожидай ответа в личные сообщения.",
            ephemeral=True,
        )


class RejectReasonModal(discord.ui.Modal, title="Причина отклонения"):
    reason = discord.ui.TextInput(
        label="Причина",
        style=discord.TextStyle.paragraph,
        placeholder="Укажите причину отказа...",
        required=True,
        max_length=500,
    )

    def __init__(self, applicant_id: int, original_message: discord.Message):
        super().__init__()
        self.applicant_id = applicant_id
        self.original_message = original_message

    async def on_submit(self, interaction: discord.Interaction):
        if not has_staff_role(interaction):
            await interaction.response.send_message("У вас нет прав для отклонения заявок.", ephemeral=True)
            return

        guild = interaction.guild
        applicant = guild.get_member(self.applicant_id) or await interaction.client.fetch_user(self.applicant_id)

        embed = self.original_message.embeds[0]
        embed.color = discord.Color.red()
        embed.title = "Заявка отклонена"
        embed.add_field(name="Кого", value=f"<@{self.applicant_id}>", inline=True)
        embed.add_field(name="Отклонил", value=interaction.user.mention, inline=True)
        embed.add_field(name="Причина", value=self.reason.value, inline=False)
        embed.timestamp = datetime.now()
        await self.original_message.edit(embed=embed, view=None)

        dm_sent = True
        try:
            dm_embed = discord.Embed(
                title="Ваша заявка в семью отклонена",
                color=discord.Color.red(),
                timestamp=datetime.now(),
            )
            dm_embed.add_field(name="Кого", value=f"<@{self.applicant_id}>", inline=True)
            dm_embed.add_field(name="Отклонил", value=interaction.user.mention, inline=True)
            dm_embed.add_field(name="Причина", value=self.reason.value, inline=False)
            await applicant.send(embed=dm_embed)
        except discord.Forbidden:
            dm_sent = False

        msg = "Заявка отклонена, ЛС отправлено." if dm_sent else "Заявка отклонена, но ЛС игрока закрыты."
        await interaction.response.send_message(msg, ephemeral=True)


class ReviewView(discord.ui.View):
    def __init__(self, applicant_id: int):
        super().__init__(timeout=None)
        self.applicant_id = applicant_id

        accept_btn = discord.ui.Button(
            label="Принять",
            style=discord.ButtonStyle.success,
            custom_id=f"app_accept:{applicant_id}",
        )
        accept_btn.callback = self.accept_callback
        self.add_item(accept_btn)

        reject_btn = discord.ui.Button(
            label="Отклонить",
            style=discord.ButtonStyle.danger,
            custom_id=f"app_reject:{applicant_id}",
        )
        reject_btn.callback = self.reject_callback
        self.add_item(reject_btn)

    async def accept_callback(self, interaction: discord.Interaction):
        if not has_staff_role(interaction):
            await interaction.response.send_message("У вас нет прав для принятия заявок.", ephemeral=True)
            return

        guild = interaction.guild
        applicant = guild.get_member(self.applicant_id) or await interaction.client.fetch_user(self.applicant_id)

        embed = interaction.message.embeds[0]
        embed.color = discord.Color.green()
        embed.title = "Заявка принята"
        embed.add_field(name="Кого", value=f"<@{self.applicant_id}>", inline=True)
        embed.add_field(name="Принял", value=interaction.user.mention, inline=True)
        embed.timestamp = datetime.now()
        await interaction.message.edit(embed=embed, view=None)

        dm_sent = True
        try:
            dm_embed = discord.Embed(
                title="Поздравляем! Ваша заявка в семью принята",
                description="Ожидай, скоро с тобой свяжутся.",
                color=discord.Color.green(),
                timestamp=datetime.now(),
            )
            dm_embed.add_field(name="Принял", value=interaction.user.mention, inline=True)
            await applicant.send(embed=dm_embed)
        except discord.Forbidden:
            dm_sent = False

        msg = "Заявка принята, ЛС отправлено." if dm_sent else "Заявка принята, но ЛС игрока закрыты."
        await interaction.response.send_message(msg, ephemeral=True)

    async def reject_callback(self, interaction: discord.Interaction):
        if not has_staff_role(interaction):
            await interaction.response.send_message("У вас нет прав для отклонения заявок.", ephemeral=True)
            return
        await interaction.response.send_modal(
            RejectReasonModal(applicant_id=self.applicant_id, original_message=interaction.message)
        )


async def handle_apply_select(interaction: discord.Interaction, values: list[str]):
    if not APPLICATIONS_OPEN:
        await interaction.response.send_message("Сейчас набор закрыт.", ephemeral=True)
        return
    choice = values[0] if values else "family"
    label = "В семью" if choice == "family" else "В капт-состав"
    await interaction.response.send_modal(ApplicationModal(app_type=label))


HAS_V2 = hasattr(discord.ui, "LayoutView") and hasattr(discord.ui, "Container")

if HAS_V2:
    class ApplySelectV2(discord.ui.Select):
        def __init__(self):
            options = [
                discord.SelectOption(label="Заявка в семью", value="family", description="Основной набор в семью"),
                discord.SelectOption(label="Заявка в капт-состав", value="capt", description="Набор по откатам / МП"),
            ]
            super().__init__(
                placeholder="Выберите тип заявки...",
                min_values=1,
                max_values=1,
                options=options,
                custom_id="apply_type_select_v2",
            )

        async def callback(self, interaction: discord.Interaction):
            await handle_apply_select(interaction, self.values)

    class ApplyLayoutView(discord.ui.LayoutView):
        def __init__(self, has_banner: bool):
            super().__init__(timeout=None)
            items = []
            if has_banner and hasattr(discord.ui, "MediaGallery") and hasattr(discord.ui, "MediaGalleryItem"):
                items.append(discord.ui.MediaGallery(discord.ui.MediaGalleryItem(f"attachment://{BANNER_PATH}")))
            items.append(discord.ui.TextDisplay(RULES_TEXT))
            items.append(discord.ui.ActionRow(ApplySelectV2()))
            self.add_item(discord.ui.Container(*items))


class FallbackApplySelect(discord.ui.Select):
    def __init__(self):
        options = [
            discord.SelectOption(label="Заявка в семью", value="family"),
            discord.SelectOption(label="Заявка в капт-состав", value="capt"),
        ]
        super().__init__(
            placeholder="Выберите тип заявки...",
            min_values=1,
            max_values=1,
            options=options,
            custom_id="apply_type_select_fallback",
        )

    async def callback(self, interaction: discord.Interaction):
        await handle_apply_select(interaction, self.values)


class FallbackApplyView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)
        self.add_item(FallbackApplySelect())


async def send_apply_panel(channel: discord.abc.Messageable):
    has_banner = os.path.isfile(BANNER_PATH)
    files = [discord.File(BANNER_PATH, filename=BANNER_PATH)] if has_banner else []

    if HAS_V2:
        await channel.send(view=ApplyLayoutView(has_banner=has_banner), files=files)
    else:
        embed = discord.Embed(
            description=RULES_TEXT,
            color=discord.Color.from_rgb(245, 245, 245),
        )
        if has_banner:
            embed.set_image(url=f"attachment://{BANNER_PATH}")
        await channel.send(embed=embed, view=FallbackApplyView(), files=files)


class MyBot(commands.Bot):
    def __init__(self):
        super().__init__(command_prefix="!", intents=intents)

    async def setup_hook(self):
        if HAS_V2:
            self.add_view(ApplyLayoutView(has_banner=os.path.isfile(BANNER_PATH)))
        else:
            self.add_view(FallbackApplyView())
        self.tree.add_command(apply_command)
        await self.tree.sync()

    async def on_member_join(self, member: discord.Member):
        if member.bot:
            return

        lines = [f"**{WELCOME_TITLE}**", ""]
        for emoji, url in WELCOME_LINKS:
            lines.append(f"{emoji} {url}")

        embed = discord.Embed(
            description="\n".join(lines),
            color=discord.Color.from_rgb(43, 45, 49),
        )
        embed.set_footer(text=f"Sent from server: {member.guild.name}")

        files = []
        if os.path.isfile(LOGO_PATH):
            files.append(discord.File(LOGO_PATH, filename=LOGO_PATH))
            embed.set_image(url=f"attachment://{LOGO_PATH}")

        try:
            await member.send(embed=embed, files=files)
        except discord.Forbidden:
            pass

    async def on_interaction(self, interaction: discord.Interaction):
        if interaction.type == discord.InteractionType.component and interaction.data:
            custom_id = interaction.data.get("custom_id", "")
            match = re.fullmatch(r"app_(accept|reject):(\d+)", custom_id)
            if match:
                action, applicant_id_str = match.groups()
                applicant_id = int(applicant_id_str)
                if not has_staff_role(interaction):
                    await interaction.response.send_message("У вас нет прав для обработки заявок.", ephemeral=True)
                    return

                view = ReviewView(applicant_id=applicant_id)
                if action == "accept":
                    await view.accept_callback(interaction)
                else:
                    await view.reject_callback(interaction)
                return

        await super().on_interaction(interaction)

    async def on_ready(self):
        print(f"Бот запущен как {self.user} (ID: {self.user.id})")
        apply_channel = self.get_channel(APPLY_CHANNEL_ID)
        if apply_channel:
            already_sent = False
            async for msg in apply_channel.history(limit=20):
                if msg.author == self.user and msg.components:
                    already_sent = True
                    break
            if not already_sent:
                await send_apply_panel(apply_channel)


@app_commands.command(name="apply", description="Отправить панель подачи заявки (скрыто)")
async def apply_command(interaction: discord.Interaction):
    if not has_staff_role(interaction):
        await interaction.response.send_message("У вас нет прав для использования этой команды.", ephemeral=True)
        return

    await interaction.response.send_message("Отправляю панель...", ephemeral=True)
    try:
        await send_apply_panel(interaction.channel)
        await interaction.edit_original_response(content="Панель отправлена.")
    except discord.Forbidden:
        await interaction.edit_original_response(content="Нет прав на отправку сообщений в этот канал.")


bot = MyBot()
if not TOKEN:
    raise RuntimeError("Не задан DISCORD_TOKEN")
bot.run(TOKEN)