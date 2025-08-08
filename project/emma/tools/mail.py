import os
import smtplib
from email.message import EmailMessage
from email.utils import formataddr
from pathlib import Path

from dotenv import load_dotenv  # pip install python-dotenv

PORT = 587
EMAIL_SERVER = "smtp.gmail.com"

# Load the environment variables
current_dir = Path(__file__).resolve().parent if "__file__" in locals() else Path.cwd()
envars = current_dir / ".env"
load_dotenv(envars)

# Read environment variables
sender_email = 'manojvardhan4728@gmail.com'  # your Gmail email address
password_email = 'msll ajpf njyr fvqh'  # your Gmail password or App Password

def send_email_ticket(subject, receiver_email, name, comments):
    # Create the base text message.
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = formataddr(("MANOJ VARDHAN.", f"{sender_email}"))
    msg["To"] = receiver_email
    msg["BCC"] = sender_email

    # Plain text version
    # text_content = f"""
    #     Dear {name},

    #     I trust this message finds you well.

    #     {comments}

    #     Kindly review the details and take any necessary actions. Should you have any inquiries or require additional information, please feel free to reach out.

    #     Best regards,
    #     Emma
    # """

    # msg.set_content(text_content)

    # HTML version
    html_content = f"""
        <html>
        <body>
            <p>Dear {name},</p>
            <p>I trust this message finds you well.</p>
            
            {comments}

            <p>Kindly review the details and take any necessary actions. Should you have any inquiries or require additional information, please feel free to reach out.</p>

            <p>Best regards,</p>
            <p>Emma</p>
        </body>
        </html>
    """

    msg.add_alternative(html_content, subtype="html")

    with smtplib.SMTP(EMAIL_SERVER, PORT) as server:
        server.starttls()
        server.login(sender_email, password_email)
        server.sendmail(sender_email, receiver_email, msg.as_string())

