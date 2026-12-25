"""Spanish and French the way it's typed on an English keyboard: these sentences without their
accents, apostrophes and hyphens must come back as they are here (capitals and punctuation aside).

  test_accents.py [-v]     prints how many sentences and how many words come back right
"""
import os
import re
import sys
import time
import unicodedata

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

CASES = {
    "French": """j'ai mal au genou quand je monte les escaliers
la machine à laver fait un bruit bizarre
mon voisin arrête pas de faire des travaux
le frigo est vide faut faire les courses
ma belle-mère débarque demain matin
j'ai raté mon bus encore une fois
le petit a de la fièvre depuis hier soir
ma sœur m'a prêté sa voiture
t'as pensé à acheter du beurre
le chien a mangé mes chaussons
on se gèle dans ce bureau
j'ai laissé mes clés à l'intérieur
mon neveu fête ses 5 ans samedi
ils ont encore augmenté le loyer
je me suis endormi sur le canapé
la pharmacie de garde est fermée
tu me gardes une part de gâteau
je t'envoie l'adresse par message
j'ai besoin d'une rallonge électrique
faut changer les draps de la chambre d'amis
j'ai pas eu le temps de repasser ma chemise
on a croisé ton oncle au marché
je supporte plus l'odeur de la clope
j'ai cassé la vitre du salon
mes cousins viennent en août
le prof nous a donné plein de devoirs
je me suis inscrite à un cours de poterie
la réunion a duré trois heures
elle a accouché cette nuit
j'ai trouvé un portefeuille dans la rue
tes parents sont bien rentrés
mets ton écharpe il fait froid
la voisine a porté plainte contre nous
j'attends le livreur depuis ce matin
on peut décaler à jeudi si ça t'arrange
mon ordi rame grave aujourd'hui
j'ai renversé du café sur mon clavier
le chat s'est encore caché sous le lit
les ouvriers ont coupé l'eau
faut que je rende les livres à la bibliothèque
tu fais quoi pour le réveillon
mon patron m'a refusé mes congés
le parapluie est resté dans le train
le lave-vaisselle est encore bouché
ma collègue m'a passé son dossier hier
j'ai reçu un colis abîmé
t'as pensé à fermer la fenêtre
mon beau-frère a acheté une maison en Bretagne
on a raté la dernière séance
la maîtresse a demandé un cahier neuf
le fromage a une drôle d'odeur
elle m'a prévenu trop tard
je dois récupérer les enfants à la crèche
notre chaudière a été réparée ce matin
il a oublié son cartable à l'école
vous avez réservé pour combien de personnes
j'en peux plus de cette canicule
tu me rapportes une baguette et du jambon
le train est annulé on prend la voiture
il s'est cassé le poignet au ski
la moquette est tachée
j'ai la flemme de cuisiner ce soir
le médecin m'a prescrit des antibiotiques
ils se sont disputés toute la soirée
j'espère que tu vas mieux
le garagiste a changé les plaquettes
on fête la crémaillère vendredi
ta sœur m'a raconté la blague
j'ai mis le linge à sécher
les voisins ont adopté un chaton""",
    "Spanish": """se me perdió el cargador me prestas el tuyo
la lavadora hace un ruido raro cuando centrifuga
puedes regar las plantas mientras estoy fuera
se me quemó el arroz otra vez
el vecino de arriba no para de taladrar
le compré unos pendientes a mi abuela
la reunión se alargó y no pude comer
tengo la nevera vacía puedes hacer la compra
el perro se comió mis zapatillas nuevas
nos vemos en la parada del autobús a las 8
mi sobrino cumple 5 años el sábado
te presto mi paraguas si quieres
se me cayó el móvil en la piscina
hay que cambiar la bombilla del pasillo
me robaron la cartera en el metro
mi jefa me pidió que me quedara hasta tarde
tráeme una manta que tengo frío
el niño tiene fiebre y tos desde anoche
les mandé la factura la semana pasada
nos dejaron plantados en el restaurante
me puedes recoger en la estación
tu hermana me contó lo del divorcio
se nos hizo tarde y perdimos el tren
la profesora nos mandó un montón de deberes
mi cuñado se compró una moto de segunda mano
me olvidé las llaves dentro de casa
el fontanero viene el martes por la tarde
le debo una disculpa a tu madre
me apunté a clases de cerámica
los niños están jugando en el patio
guárdame un trozo de tarta
se rompió la persiana del dormitorio
os quedáis a cenar o os vais ya
mi abuelo ronca como un tractor
el pan está duro compra otro
el examen fue más difícil de lo que pensaba
te mando la ubicación por WhatsApp
la farmacia de guardia está cerrada
necesito un enchufe para cargar el portátil
se me hace raro no verte por aquí
nos subieron el alquiler otra vez
me quedé dormido en el sofá
la sopa está sosa échale sal
ayer nos cruzamos con tu tío en el mercado
me prestas tu taladro el domingo
se le olvidó la mochila en el autobús
mi suegra hizo lentejas para todos
nos cobraron de más en la gasolinera
le pedí al camarero otra servilleta
el gato arañó el sofá nuevo
te guardé un asiento en la segunda fila
se nos acabó el papel higiénico
mi hermano se cortó el dedo cocinando
la vecina me regaló unos tomates
ya regaste el jardín o lo hago yo
os esperamos en la puerta del teatro
me quedé sin batería en medio de la llamada
le dieron el alta a mi padre
me manché la camisa con salsa
el casero no nos arregla la caldera
se atascó el fregadero otra vez
les llevamos un pastel de zanahoria
mi nieta aprendió a nadar este verano
el cartero dejó un aviso en el buzón
cuánto te costó la bufanda
nos encontramos una cartera en la acera
se me pegó la canción de la radio
déjame las tijeras un momento
el peluquero me cortó demasiado
no sé dónde puse el mando de la tele""",
}


def typed(text: str) -> str:
    plain = unicodedata.normalize("NFD", text.lower().replace("ñ", "\0").replace("œ", "oe"))
    plain = "".join(c for c in plain if not unicodedata.combining(c)).replace("\0", "ñ")
    return plain.replace("'", "").replace("-", " ")


def words(text: str) -> list[str]:
    return re.findall(r"[\w']+", text.lower().replace("’", "'").replace("œ", "oe").replace("-", " "))


if __name__ == "__main__":
    from engine import Engine
    e = Engine(max_modes=8)
    for lang, block in CASES.items():
        for g, h in [(0.25, 0), (0.5, 0.5), (0.75, 0)]:
            whole = right = n = 0
            t0 = time.time()
            for want in block.splitlines():
                out = e.correct(typed(want), g, h)["text"]
                a, b = words(out), words(want)
                hit = sum(min(a.count(w), b.count(w)) for w in set(b))
                right, n, whole = right + hit, n + max(len(a), len(b)), whole + (a == b)
                if a != b and "-v" in sys.argv:
                    print(f"  g{g} h{h}: {typed(want)!r} -> {out!r}")
            print(f"{lang} g{g} h{h}: {whole}/{len(block.splitlines())} sentences and {right / n:.1%} of words right ({time.time() - t0:.0f}s)")
