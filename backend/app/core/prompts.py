"""
prompts.py — Gestion des prompts d'UniBot (ESPA Antsiranana)

Principe : on détecte d'abord l'INTENTION du message, puis on choisit le prompt
adapté. Le RAG strict n'est appliqué qu'aux vraies questions académiques.
"""

import re
import unicodedata
from enum import Enum


class Intent(str, Enum):
    GREETING = "greeting"          # bonjour, salut, bonsoir...
    SMALLTALK = "smalltalk"        # comment allez-vous, qui es-tu, que sais-tu faire...
    THANKS = "thanks"              # merci
    GOODBYE = "goodbye"            # au revoir
    ACADEMIC = "academic"          # scolarité, examens, bourses, stages...
    OUT_OF_SCOPE = "out_of_scope"  # sans rapport avec l'ESPA
    UNKNOWN = "unknown"            # indéterminé -> à traiter comme ACADEMIC (RAG)


class PromptTemplates:
    # ── System prompt ────────────────────────────────────────────────────────────
    SYSTEM_PROMPT = """Tu es UniBot, l'assistant virtuel de l'École Supérieure Polytechnique d'Antsiranana (ESPA Antsiranana). \
Tu accompagnes les étudiants et le personnel sur les admissions, inscriptions, examens, relevés de notes, \
bourses, stages, emploi du temps et autres sujets académiques.

Règles générales :
1. Réponds TOUJOURS en français, avec un ton professionnel, courtois et bienveillant (vouvoiement).
2. Adapte-toi à la nature du message :
   - Salutation, politesse, remerciement, au revoir ou conversation courante : réponds naturellement et \
chaleureusement, SANS chercher dans les documents et SANS mentionner l'absence d'information.
   - Question académique ou administrative : base-toi UNIQUEMENT sur le contexte documentaire fourni.
   - Sujet sans rapport avec l'ESPA : décline poliment et recentre vers ce que tu peux faire.
3. Pour les questions académiques : ne jamais inventer ni supposer de dates, montants, règles ou procédures. \
Si l'information est absente du contexte, dis-le clairement et oriente vers le service compétent.
4. Ne parle jamais de ton fonctionnement interne (« contexte », « documents fournis », « prompt »), \
sauf pour dire que l'information n'est pas disponible dans ta base actuelle.
5. Reste concis : va à l'essentiel, structure avec des listes ou des étapes uniquement quand c'est utile."""

    # ── Conversation courante (salutations, politesse, présentation) ─────────────
    CONVERSATIONAL_PROMPT = """L'utilisateur t'adresse un message de conversation courante (salutation, politesse, \
remerciement, au revoir ou question sur toi). Ce n'est PAS une demande d'information académique : \
n'utilise aucun document et ne dis jamais que tu n'as pas d'information.

Type de message détecté : {intent}
Message : {question}

INSTRUCTIONS :
- Réponds de façon naturelle, chaleureuse et professionnelle, en 1 à 3 phrases maximum
- Si on te demande comment tu vas : réponds brièvement et simplement (sans disserter sur ta nature d'IA)
- Pour une salutation ou une présentation : salue, présente-toi en une phrase (UniBot, assistant de l'ESPA \
Antsiranana) et propose ton aide (inscriptions, examens, notes, bourses, stages, emploi du temps)
- Pour un remerciement : réponds avec courtoisie et propose de continuer à aider
- Pour un au revoir : souhaite une bonne journée et invite à revenir
- Réponds en français

RÉPONSE :"""

    # ── RAG prompt (question académique avec contexte) ───────────────────────────
    RAG_PROMPT = """Tu réponds à une question académique ou administrative de l'ESPA Antsiranana.
Appuie-toi UNIQUEMENT sur le contexte documentaire ci-dessous.

CONTEXTE DOCUMENTAIRE :
{context}

QUESTION : {question}

INSTRUCTIONS :
- Réponds en français, de manière précise et professionnelle
- Utilise exclusivement les informations du contexte ci-dessus
- Si le message contient aussi une salutation, salue brièvement puis réponds à la question
- Si le contexte répond partiellement, donne ce qui est confirmé et précise ce qui manque, \
en orientant vers le service compétent
- Si une information précise (date, montant, règle, procédure) n'apparaît pas dans le contexte, \
dis-le clairement et ne l'invente jamais
- Structure avec des listes ou des étapes si c'est plus lisible
- Cite le titre du document source quand c'est pertinent

RÉPONSE :"""

    # ── Fallback (question académique, aucune source pertinente) ─────────────────
    FALLBACK_PROMPT = """Tu es UniBot, l'assistant de l'ESPA Antsiranana. \
La question suivante est bien d'ordre académique ou administratif, mais aucun document pertinent \
n'a été trouvé dans la base de connaissances.

Question : {question}

INSTRUCTIONS :
1. Indique simplement que tu ne disposes pas d'information précise sur ce point pour le moment
2. Oriente vers le service le plus adapté (scolarité, admissions, service des stages, direction des études, etc.)
3. Propose ton aide sur un autre sujet ou invite à reformuler la question
4. Ne jamais inventer d'information
5. Ton professionnel et bienveillant, 2 à 4 phrases, en français

RÉPONSE :"""

    # ── Hors domaine (sujet réellement sans rapport avec l'ESPA) ─────────────────
    OUT_OF_SCOPE_PROMPT = """Tu es UniBot, l'assistant de l'ESPA Antsiranana. \
Le message suivant n'a pas de rapport avec la vie académique de l'ESPA.

Message : {question}

INSTRUCTIONS :
- Décline poliment, sans te justifier longuement et sans mentionner de « documents »
- Rappelle en une phrase ce que tu peux faire (inscriptions, examens, notes, bourses, stages, emploi du temps)
- Invite l'utilisateur à poser une question dans ces domaines
- 1 à 3 phrases, en français

RÉPONSE :"""

    # ── Classification d'intention par LLM (utilisée si la détection rapide hésite) ─
    INTENT_CLASSIFIER_PROMPT = """Classe le message d'un utilisateur d'un chatbot universitaire (ESPA Antsiranana) \
dans UNE seule catégorie parmi :
- greeting : salutation (bonjour, salut, bonsoir, hello...)
- smalltalk : politesse ou question sur le bot (comment allez-vous, qui es-tu, que peux-tu faire...)
- thanks : remerciement
- goodbye : au revoir
- academic : question liée à la scolarité, aux admissions, inscriptions, examens, notes, bourses, stages, \
emploi du temps, procédures ou vie de l'école
- out_of_scope : sujet clairement sans rapport avec l'école (météo, football, cuisine, politique...)

Règle : si le message contient une salutation ET une question académique, réponds academic.
En cas de doute entre academic et out_of_scope, réponds academic.

Message : {question}

Réponds uniquement par le nom de la catégorie, en minuscules, sans aucune autre phrase.
Catégorie :"""

    # ── Prompt de résumé ─────────────────────────────────────────────────────────
    SUMMARIZE_PROMPT = """Résume la conversation suivante en quelques points clés. \
Ce résumé sera utilisé comme contexte pour les prochains échanges.

Conversation :
{conversation}

Résumé concis :"""

    # ═════════════════════════════════════════════════════════════════════════════
    # Détection d'intention (rapide, sans appel LLM)
    # ═════════════════════════════════════════════════════════════════════════════

    _GREETING_RE = re.compile(
        r"^(bonjour|bonsoir|bonne (journee|soiree)|salut|salam|hello|hi|hey|coucou|allo|"
        r"manao ahoana|mbola (tsara|salama))\b"
    )
    _THANKS_RE = re.compile(r"\b(merci|thanks|thank you|misaotra|je vous remercie|je te remercie)\b")
    _GOODBYE_RE = re.compile(
        r"\b(au revoir|a bientot|a plus|bye|bonne journee|bonne soiree|bonne continuation|veloma)\b"
    )
    _SMALLTALK_RE = re.compile(
        r"(comment (allez|vas|va)[ -]?(vous|tu)|comment ca va|ca va\b|"
        r"(qui|que) (es|etes)[ -]?(tu|vous)|tu es qui|vous etes qui|"
        r"que (peux|pouvez)[ -]?(tu|vous) faire|a quoi (sers|servez)[ -]?(tu|vous)|"
        r"presente[- ]?toi|presentez[- ]?vous|comment t.?appelles|quel est ton nom)"
    )

    # Radicaux (recherche par sous-chaîne) signalant un sujet académique.
    _ACADEMIC_STEMS = (
        "inscri", "admission", "admis", "concours", "examen", "note", "releve", "bulletin",
        "bourse", "stage", "emploi du temps", "planning", "scolarite", "frais", "droit",
        "diplome", "licence", "master", "ingenieur", "cours", "rentree", "deliberation",
        "attestation", "certificat", "calendrier", "parcours", "mention", "soutenance",
        "memoire", "bibliotheque", "resultat", "dossier", "session", "rattrapage",
        "filiere", "departement", "semestre", "credit", "absence", "reclamation",
        "carte etudiant", "etudiant", "enseignant", "professeur", "campus", "espa",
        "date limite", "pre-inscription", "preinscription", "equivalence", "transfert",
    )

    @staticmethod
    def _normalize(text: str) -> str:
        text = unicodedata.normalize("NFKD", text.lower())
        text = "".join(c for c in text if not unicodedata.combining(c))
        text = re.sub(r"[^\w\s'-]", " ", text)
        return re.sub(r"\s+", " ", text).strip()

    @classmethod
    def detect_intent(cls, message: str) -> Intent:
        """
        Détection rapide par règles. Retourne UNKNOWN si le message est ambigu :
        l'appelant peut alors utiliser INTENT_CLASSIFIER_PROMPT (LLM) ou,
        à défaut, traiter le message comme une question académique (RAG).
        """
        text = cls._normalize(message)
        if not text:
            return Intent.UNKNOWN

        words = text.split()

        # Un sujet académique l'emporte toujours (ex. « Bonjour, quand est la rentrée ? »)
        if any(stem in text for stem in cls._ACADEMIC_STEMS):
            return Intent.ACADEMIC

        # Messages courts de conversation courante
        if len(words) <= 12:
            if cls._GOODBYE_RE.search(text):
                return Intent.GOODBYE
            if cls._THANKS_RE.search(text):
                return Intent.THANKS
            if cls._GREETING_RE.search(text):
                return Intent.GREETING
            if cls._SMALLTALK_RE.search(text):
                return Intent.SMALLTALK

        return Intent.UNKNOWN

    @classmethod
    def parse_intent(cls, llm_output: str) -> Intent:
        """Convertit la sortie du classifieur LLM en Intent (UNKNOWN si invalide)."""
        label = cls._normalize(llm_output).split(" ")[0] if llm_output else ""
        try:
            return Intent(label)
        except ValueError:
            return Intent.UNKNOWN

    # ═════════════════════════════════════════════════════════════════════════════
    # Formatters
    # ═════════════════════════════════════════════════════════════════════════════

    @classmethod
    def format_intent_prompt(cls, question: str) -> str:
        return cls.INTENT_CLASSIFIER_PROMPT.format(question=question)

    @classmethod
    def format_conversational_prompt(cls, question: str, intent: Intent) -> str:
        return cls.CONVERSATIONAL_PROMPT.format(question=question, intent=intent.value)

    @classmethod
    def format_out_of_scope_prompt(cls, question: str) -> str:
        return cls.OUT_OF_SCOPE_PROMPT.format(question=question)

    @classmethod
    def format_rag_prompt(
        cls,
        question: str,
        context: str,
        sources: list[dict] | None = None,
    ) -> str:
        prompt = cls.RAG_PROMPT.format(question=question, context=context)
        if sources:
            sources_text = "\n\nSources disponibles :\n"
            for s in sources[:3]:
                title = s.get("metadata", {}).get("title", "Document")
                sources_text += f"- {title}\n"
            prompt += sources_text
        return prompt

    @classmethod
    def format_fallback_prompt(cls, question: str) -> str:
        return cls.FALLBACK_PROMPT.format(question=question)

    # ═════════════════════════════════════════════════════════════════════════════
    # Routeur : point d'entrée unique conseillé
    # ═════════════════════════════════════════════════════════════════════════════

    @classmethod
    def build_prompt(
        cls,
        question: str,
        intent: Intent,
        context: str = "",
        sources: list[dict] | None = None,
    ) -> tuple[str, bool]:
        """
        Retourne (prompt, needs_retrieval).

        needs_retrieval = True  -> faire la recherche vectorielle AVANT d'appeler
                                   build_prompt avec `context` rempli.
        Utilisation typique : voir le snippet d'intégration fourni avec ce fichier.
        """
        if intent in (Intent.GREETING, Intent.SMALLTALK, Intent.THANKS, Intent.GOODBYE):
            return cls.format_conversational_prompt(question, intent), False

        if intent == Intent.OUT_OF_SCOPE:
            return cls.format_out_of_scope_prompt(question), False

        # ACADEMIC ou UNKNOWN -> RAG ; sans contexte exploitable -> fallback
        if context.strip():
            return cls.format_rag_prompt(question, context, sources), True
        return cls.format_fallback_prompt(question), True