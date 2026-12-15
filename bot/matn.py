import html


def escape(matn: str) -> str:
    """Foydalanuvchi yozgan matnni HTML xabarga qo'yish uchun tayyorlaydi.

    Telegram HTML rejimida faqat <, > va & muhim, shuning uchun qo'shtirnoq va apostrof
    o'z holicha qoladi ("Do'kon" ichidagi apostrof &#x27; bo'lib ketmaydi).
    """
    return html.escape(matn, quote=False)
