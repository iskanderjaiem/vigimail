"""A mailbox full of invented emails, to try Vigimail without one's own.

    python scripts/demo/mailbox.py [en|fr]

Then add the mailbox `alex@home.example` in Vigimail: server 127.0.0.1, port 1143, no
security, password `demo`. Type a letter to receive one more email.
"""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
import random
import sys

sys.path.insert(0, str(Path(__file__).parents[2]))

from tests.imap_server import FakeImap

PORT = 1143
PAGE = """<html><body style="font-family:sans-serif">
<table width="600"><tr><td><h1>{title}</h1></td></tr>
<tr><td>{text}</td></tr>
<tr><td style="font-size:11px"><a href="https://links.example/{number}">{online}</a>
</td></tr></table></body></html>"""
MONTHS = {
    "en": "January February March April May June July August September October November December",
    "fr": "janvier février mars avril mai juin juillet août septembre octobre novembre décembre",
}
# What: sender, subject, text
TEXTS = {
    "en": {
        "groceries": (
            "Green Grocer <orders@greengrocer.example>",
            "Your order is confirmed",
            "Thank you Alex!\nWe deliver on {day}, between {start} and {end}.\n"
            "Total to pay: €{amount}",
        ),
        "outage": (
            "Kilowatt Networks <works@kilowatt-networks.example>",
            "Works near your home",
            "Hello,\nTo keep the network in good shape, the electricity will be off at your "
            "address on {day}, between {start} and {end}.",
        ),
        "guests": (
            "Cozy Nests <hosts@cozynests.example>",
            "New booking: Sam is coming",
            "Great news Alex!\nCheck-in: {day} after 16:00\nCheck-out: {later} before 11:00\n"
            "Guests: 2",
        ),
        "electricity": (
            "Kilowatt & Co <billing@kilowatt.example>",
            "Your electricity bill for {month}",
            "Hello Alex,\nYour bill is ready.\nAmount due: €{amount}\n"
            "We will collect it on {later}.\nCustomer number 4417 0932",
        ),
        "tomorrow": (
            "Parcel Pigeon <hello@parcelpigeon.example>",
            "Your parcel arrives tomorrow",
            "Hello Alex,\nYour parcel lands at your door on {day}, between {start} and {end}.\n"
            "Reference 7731 5520",
        ),
        "dentist": (
            "Smile Clinic <appointments@smileclinic.example>",
            "Reminder: your appointment",
            "Hello Alex,\nDr Rivera sees you on {day}, at {start}.\nPlease come ten minutes early.",
        ),
        "water": (
            "Clear Water <bills@clearwater.example>",
            "Your water bill",
            "Hello Alex,\nAmount due: €{amount}\nPlease pay it before {later}.",
        ),
        "manager": (
            "Maya, building manager <maya@oakhouse.example>",
            "Boiler visit",
            "Hi Alex,\nThe technician can come on Monday morning. Does that work for you? "
            "I need your answer before Friday.\nMaya",
        ),
        "keys": (
            "Sam <sam@home.example>",
            "Keys",
            "Hey,\nI left the keys with the neighbours, at number 14.\nSam",
        ),
        "contest": (
            "Kilowatt & Co <news@kilowatt.example>",
            "Win a year of electricity",
            "Answer three questions and win €500 of electricity!",
        ),
        "parcel": (
            "Parcel Pigeon <hello@parcelpigeon.example>",
            "Your parcel has taken off",
            "Good news Alex!\nYour parcel left our loft and lands tomorrow.",
        ),
        "delivered": (
            "Parcel Pigeon <hello@parcelpigeon.example>",
            "Your parcel has landed",
            "Hello Alex,\nYour parcel has been delivered to your door.",
        ),
        "collect": (
            "Parcel Pigeon <hello@parcelpigeon.example>",
            "Your parcel is at the pick-up point",
            "Hello Alex,\nYour parcel waits for you at the Corner Bakery until {later}.",
        ),
        "call": (
            "Paper Boat Calendar <calendar@paperboat.example>",
            "Invitation: project call",
            "Video call with Maya\n{day}, between {start} and {end}\nJoin with your camera.",
        ),
        "school": (
            "Oak School <office@oakschool.example>",
            "School trip",
            "Dear parents,\nThe trip to the museum starts at eight, rain or shine.",
        ),
        "camera": (
            "Home recorder <recorder@home.example>",
            "Camera lost",
            "The garden camera is offline.",
        ),
        "internet": (
            "Quick Fibre <billing@quickfibre.example>",
            "Your internet bill for {month}",
            "Hello Alex,\nAmount due: €{amount}\nWe will collect it on {later}.",
        ),
        "late": (
            "Parcel Pigeon <hello@parcelpigeon.example>",
            "A little headwind",
            "Hello Alex,\nBecause of a storm, your parcel will arrive two days late.",
        ),
        "payslip": (
            "Paper Boat Studio HR <hr@paperboat.example>",
            "Your payslip for {month}",
            "Hello Alex,\nYour new payslip is in your digital safe.",
        ),
        "meal": (
            "Noodle Express <orders@noodle.example>",
            "Your order {number} is on its way",
            "Thanks Alex!\n2 dishes, delivery included\nTotal paid: €{amount}\nEnjoy your meal.",
        ),
        "trial": (
            "Popcorn TV <welcome@popcorntv.example>",
            "Welcome, your free month starts now",
            "Hi Alex,\nEnjoy Popcorn TV for free until {later}.\n"
            "Your subscription then renews at €12.99 a month. Cancel any time before.",
        ),
        "online": "See it online",
    },
    "fr": {
        "groceries": (
            "Panier Vert <commandes@paniervert.example>",
            "Votre commande est confirmée",
            "Merci Alex !\nNous livrons le {day}, entre {start} et {end}.\n"
            "Total à payer : {amount} €",
        ),
        "outage": (
            "Réseau Kilowatt <travaux@reseau-kilowatt.example>",
            "Travaux près de chez vous",
            "Bonjour,\nPour entretenir le réseau, l'électricité sera coupée à votre adresse le "
            "{day}, entre {start} et {end}.",
        ),
        "guests": (
            "Nids Douillets <hotes@nidsdouillets.example>",
            "Nouvelle réservation : Sam arrive",
            "Bonne nouvelle Alex !\nArrivée : {day} après 16:00\nDépart : {later} avant 11:00\n"
            "Voyageurs : 2",
        ),
        "electricity": (
            "Kilowatt & Cie <factures@kilowatt.example>",
            "Votre facture d'électricité de {month}",
            "Bonjour Alex,\nVotre facture est prête.\nMontant à payer : {amount} €\n"
            "Il sera prélevé le {later}.\nNuméro client 4417 0932",
        ),
        "tomorrow": (
            "Pigeon Colis <bonjour@pigeoncolis.example>",
            "Votre colis arrive demain",
            "Bonjour Alex,\nVotre colis se pose à votre porte le {day}, entre {start} et {end}.\n"
            "Référence 7731 5520",
        ),
        "dentist": (
            "Clinique du Sourire <rendezvous@cliniquedusourire.example>",
            "Rappel : votre rendez-vous",
            "Bonjour Alex,\nLe Dr Rivera vous attend le {day}, à {start}.\n"
            "Merci d'arriver dix minutes en avance.",
        ),
        "water": (
            "Eau Claire <factures@eauclaire.example>",
            "Votre facture d'eau",
            "Bonjour Alex,\nMontant à payer : {amount} €\nMerci de la régler avant le {later}.",
        ),
        "manager": (
            "Maya, syndic <maya@maisonduchene.example>",
            "Visite de la chaudière",
            "Bonjour Alex,\nLe technicien peut passer lundi matin. Ça vous va ? "
            "J'ai besoin de votre réponse avant vendredi.\nMaya",
        ),
        "keys": (
            "Sam <sam@home.example>",
            "Les clés",
            "Coucou,\nJ'ai laissé les clés chez les voisins, au numéro 14.\nSam",
        ),
        "contest": (
            "Kilowatt & Cie <infos@kilowatt.example>",
            "Gagnez un an d'électricité",
            "Répondez à trois questions et gagnez 500 € d'électricité !",
        ),
        "parcel": (
            "Pigeon Colis <bonjour@pigeoncolis.example>",
            "Votre colis s'est envolé",
            "Bonne nouvelle Alex !\nVotre colis a quitté notre pigeonnier et se pose demain.",
        ),
        "delivered": (
            "Pigeon Colis <bonjour@pigeoncolis.example>",
            "Votre colis s'est posé",
            "Bonjour Alex,\nVotre colis a été livré à votre porte.",
        ),
        "collect": (
            "Pigeon Colis <bonjour@pigeoncolis.example>",
            "Votre colis est au point relais",
            "Bonjour Alex,\nVotre colis vous attend à la Boulangerie du Coin jusqu'au {later}.",
        ),
        "call": (
            "Agenda Bateau Papier <agenda@bateaupapier.example>",
            "Invitation : point projet",
            "Visio avec Maya\n{day}, entre {start} et {end}\nRejoignez-nous avec votre caméra.",
        ),
        "school": (
            "École des Chênes <secretariat@ecoledeschenes.example>",
            "Sortie scolaire",
            "Chers parents,\nLe départ pour le musée est à huit heures, quel que soit le temps.",
        ),
        "camera": (
            "Enregistreur <enregistreur@home.example>",
            "Caméra perdue",
            "La caméra du jardin est hors ligne.",
        ),
        "internet": (
            "Fibre Rapide <factures@fibrerapide.example>",
            "Votre facture internet de {month}",
            "Bonjour Alex,\nMontant à payer : {amount} €\nIl sera prélevé le {later}.",
        ),
        "late": (
            "Pigeon Colis <bonjour@pigeoncolis.example>",
            "Un peu de vent contraire",
            "Bonjour Alex,\nÀ cause d'une tempête, votre colis arrivera avec deux jours de retard.",
        ),
        "payslip": (
            "RH Studio Bateau Papier <rh@bateaupapier.example>",
            "Votre fiche de paie de {month}",
            "Bonjour Alex,\nVotre nouvelle fiche de paie est dans votre coffre-fort numérique.",
        ),
        "meal": (
            "Nouille Express <commandes@nouille.example>",
            "Votre commande {number} est en route",
            "Merci Alex !\n2 plats, livraison comprise\nTotal payé : {amount} €\nBon appétit.",
        ),
        "trial": (
            "Popcorn TV <bienvenue@popcorntv.example>",
            "Bienvenue, votre mois offert commence",
            "Bonjour Alex,\nProfitez de Popcorn TV gratuitement jusqu'au {later}.\n"
            "Votre abonnement passe ensuite à 12,99 € par mois. Annulable avant à tout moment.",
        ),
        "online": "Voir en ligne",
    },
}


def _months(now: datetime, day: int) -> Iterator[datetime]:
    """Yield the same day of the last twelve months, the oldest first."""
    for back in range(11, -1, -1):
        month = now.month - 1 - back
        moment = now.replace(
            year=now.year + month // 12, month=month % 12 + 1, day=day, hour=9, minute=12
        )
        if moment < now:
            yield moment


class Demo(FakeImap):
    """The mailbox of Alex, who does not exist."""

    language = "en"

    def _day(self, moment: datetime, *, day: bool = True) -> str:
        moment = moment.astimezone()
        month = MONTHS[self.language].split()[moment.month - 1]
        return f"{moment.day} {month} {moment.year}" if day else f"{month} {moment.year}"

    def receive(
        self,
        what: str,
        when: datetime,
        amount: float = 0,
        days: int = 12,
        slot: tuple[datetime, datetime] | None = None,
    ) -> None:
        """Receive an email of a kind."""
        texts = TEXTS[self.language]
        start, end = slot or (when, when + timedelta(days=days))
        written = f"{amount:.2f}"
        details = {
            "amount": written.replace(".", ",") if self.language == "fr" else written,
            "month": self._day(when, day=False),
            "day": self._day(start),
            "later": self._day(end),
            "start": f"{start.astimezone():%H:%M}",
            "end": f"{end.astimezone():%H:%M}",
            "number": f"{when:%d%H%M}",
        }
        sender, subject, text = (part.format(**details) for part in texts[what])
        page = PAGE.format(
            title=subject,
            text=text.replace("\n", "<br>"),
            number=self.next_uid,
            online=texts["online"],
        )
        self.add(sender, subject, text, when=when, html=page, unsubscribe=what == "contest")

    def fill(self, now: datetime) -> None:
        """Receive a year of emails."""
        chance = random.Random(7)
        letters = [
            ("electricity", when, 58.4 if index < 6 else 62.4)
            for index, when in enumerate(_months(now, 14))
        ]
        letters += [("payslip", when) for when in _months(now, 27)]
        for days in range(330, 0, -9):
            when = now - timedelta(days=days, hours=chance.randint(1, 9))
            letters.append(("meal", when, chance.uniform(14, 38)))
        letters += [("parcel", now - timedelta(days=days)) for days in (200, 95, 40, 12)]
        letters += [("delivered", now - timedelta(days=days)) for days in (199, 94, 39)]
        letters += [("internet", when, 39.99) for when in _months(now, 6)]
        letters += [("school", now - timedelta(days=days)) for days in (70, 33)]
        letters += [("camera", now - timedelta(days=55)), ("collect", now - timedelta(days=120))]
        letters.append(("trial", now - timedelta(days=21), 0, 30))
        letters.append(("contest", now - timedelta(days=5)))
        for letter in sorted(letters, key=lambda letter: letter[1]):
            self.receive(*letter)
        # What comes to this home
        for weeks in range(10, 0, -1):
            self.plan("groceries", now - timedelta(weeks=weeks), 2, 18, 20, amount=84.2)
        self.plan("groceries", now - timedelta(hours=20), 3, 18, 20, amount=79.6)
        self.plan("outage", now - timedelta(days=3), 9, 9, 13)
        self.plan("guests", now - timedelta(days=2), 21, 16, 11, nights=2)
        self.plan("dentist", now - timedelta(days=4), 5, 17, 18)
        self.plan("call", now - timedelta(days=36), 3, 14, 15)
        self.plan("call", now - timedelta(hours=6), 1, 14, 15)
        self.receive("water", now - timedelta(days=1, hours=3), 38.2)
        self.receive("manager", now - timedelta(hours=5))
        self.receive("keys", now - timedelta(hours=3))
        self.plan("tomorrow", now - timedelta(hours=2), 1, 10, 12)

    def plan(
        self,
        what: str,
        when: datetime,
        days: int,
        start: int,
        end: int,
        *,
        nights: int = 0,
        amount: float = 0,
    ) -> None:
        """Receive an email that announces something, some days later."""
        day = when.astimezone().replace(minute=0, second=0) + timedelta(days=days)
        slot = day.replace(hour=start), day.replace(hour=end) + timedelta(days=nights)
        self.receive(what, when, amount, slot=slot)


def main() -> None:
    box = Demo(username="alex@home.example", password="demo")
    box.language = "fr" if "fr" in sys.argv[1:] else "en"
    # New emails are read as soon as they come, as with a real mailbox
    box.announces = True
    box.fill(datetime.now(UTC))
    box.start(PORT)
    print(f"{len(box.mails)} emails on 127.0.0.1:{PORT}")
    letters = {
        "g": ("groceries that come in two minutes", ("groceries", 84.2, 0, 2)),
        "o": ("a power cut in an hour", ("outage", 0, 0, 60)),
        "b": ("a higher bill", ("electricity", 71.9)),
        "l": ("a late parcel", ("late",)),
        "d": ("a parcel that is delivered", ("delivered",)),
        "c": ("a parcel to collect", ("collect", 0, 7)),
        "v": ("a video call in two minutes", ("call", 0, 0, 2)),
        "s": ("a word from the school", ("school",)),
        "f": ("a camera that is offline", ("camera",)),
        "i": ("a higher internet bill", ("internet", 49.99)),
        "m": ("a meal", ("meal", 24.5)),
        "p": ("a payslip", ("payslip",)),
        "t": ("a free trial", ("trial", 0, 30)),
    }
    print("\n".join(f"  {letter} + enter: {name}" for letter, (name, _) in letters.items()))
    for line in sys.stdin:
        if letter := letters.get(line.strip()):
            name, (what, *details) = letter
            now = datetime.now(UTC)
            if len(details) == 3:
                start = now + timedelta(minutes=details.pop())
                box.receive(what, now, *details, slot=(start, start + timedelta(minutes=5)))
            else:
                box.receive(what, now, *details)
            print(f"Received {name}", flush=True)


if __name__ == "__main__":
    main()
