"""NM-018 actor and target extraction. CPU only: spaCy's small English parser plus WordNet.

NM-017 took agents and targets from the headline's dependency parse, but only for named
entities, so "gunmen", "the army" and "drones" were never actors, and it found the agent in only
22% of held-out articles. NM-018 changes five things, each behind a switch for the ablations:

  common_nouns  a common noun can be an actor when WordNet files one of its first senses under
                people or groups (noun.person, noun.group), or under vehicles and weapons; a
                target may also be any artifact (a dam, a tanker, buses). The decision comes
                from WordNet, not from a list written for the test stories.
  passive       a past participle with a subject and no "have" is passive, in headlines too
                ("Tanker seized by pirates", "Five fishermen kidnapped"); its subject is the
                target and the "by" object the agent; a participle modifying a noun
                ("systems hit by hackers") makes that noun the target
  reporting     reporting verbs ("say", "confirm", "condemn") are skipped in favour of their
                complement clause, "accuse X of" and "blame X for" make X the agent of the
                complement, and "X claims attack" makes X the attacker
  nominal       event nouns carry roles too: "Iran's seizure of Gulf Star", "attack on the
                convoy", "Djibo convoy attack"
  reversing     "lose to", "fall to", "suffer defeat at the hands of" swap the roles, and
                intransitive verbs whose subject is a thing ("ferry capsizes") or that only
                happen to people ("climbers die") make the subject a target

The headline is read first. The excerpt's main clause only fills a role the headline left empty
(`excerpt`), so a sub-event such as "as the coast guard pulled 210 people from the sea" does
not override the headline. Nothing here is used by the production worker.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache

from embedding_service.experiments.aspects import canonical, country_words, parse

PERSON_LEX = {"noun.person", "noun.group"}
REPORTING = {"say", "tell", "report", "announce", "confirm", "add", "state", "allege", "warn", "believe", "fear",
             "condemn", "describe", "insist", "deny", "acknowledge", "according", "estimate", "show", "suggest",
             "reveal", "quote", "cite", "urge", "call"}
ACCUSING = {"accuse", "blame", "charge"}          # accuse X of V-ing, blame X for N: X is the agent of V or N
CLAIMING = {"claim"}                              # X claims attack: X is the attacker
REVERSING = {"lose", "fall", "suffer", "succumb", "bow", "concede"}
UNACCUSATIVE_PEOPLE = {"die", "drown", "perish", "starve", "disappear", "vanish", "go", "remain", "survive"}
QUANTITY_HEADS = {"dozen", "dozens", "hundred", "hundreds", "thousand", "thousands", "scores", "number", "group",
                  "handful", "couple", "pair", "crowd", "at", "least"}
PLACE_PREPS = {"in", "near", "at", "off", "outside", "across", "over", "from", "into", "on", "around", "through",
               "inside", "along", "above", "below", "under", "within", "toward", "towards", "via", "past"}
TARGET_PREPS = {"against", "on", "at", "for", "upon", "into"}
NAME_LABELS = {"PERSON", "ORG", "NORP", "GPE", "PRODUCT"}
NON_ACTOR_LABELS = {"DATE", "TIME", "CARDINAL", "QUANTITY", "MONEY", "PERCENT", "ORDINAL", "LOC", "FAC"}
SUBJECTS = {"nsubj", "nsubjpass", "csubj"}


@dataclass(frozen=True)
class RoleOptions:
    common_nouns: bool = True
    passive: bool = True
    reporting: bool = True
    nominal: bool = True
    reversing: bool = True
    excerpt: bool = True


NM018 = RoleOptions()


@dataclass
class Roles:
    agents: set[str]
    targets: set[str]

    def text(self) -> str:
        bits = []
        if self.agents:
            bits.append("by " + ", ".join(sorted(self.agents)))
        if self.targets:
            bits.append("against " + ", ".join(sorted(self.targets)))
        return "; ".join(bits) or "unknown"


@lru_cache(maxsize=1)
def _wordnet():
    from nltk.corpus import wordnet
    try:
        wordnet.ensure_loaded()
    except LookupError as error:  # pragma: no cover - environment problem, explained to the user
        raise RuntimeError("WordNet data missing: python -m nltk.downloader -d ~/nltk_data wordnet") from error
    return wordnet


@lru_cache(maxsize=1)
def _vehicle_roots():
    wn = _wordnet()
    return {wn.synset(name) for name in ("vehicle.n.01", "craft.n.02", "weapon.n.01", "aircraft.n.01")}


@lru_cache(maxsize=8192)
def noun_kind(lemma: str) -> str | None:
    """'actor' for people, groups, vehicles and weapons; 'thing' for other artifacts; else None.
    Looks at a noun's first three WordNet senses."""
    wn = _wordnet()
    base = wn.morphy(lemma.lower(), wn.NOUN) or lemma.lower()
    senses = wn.synsets(base, wn.NOUN)
    if any(s.lexname() in PERSON_LEX for s in senses[:5]):
        return "actor"          # "forces": the military sense is the fourth
    kind = None
    for sense in senses[:3]:
        if sense.lexname() == "noun.artifact":
            closure = set(sense.closure(lambda s: s.hypernyms()))
            if closure & _vehicle_roots():
                return "actor"
            kind = "thing"
    return kind


@lru_cache(maxsize=8192)
def is_event_noun(lemma: str) -> bool:
    wn = _wordnet()
    base = wn.morphy(lemma.lower(), wn.NOUN) or lemma.lower()
    senses = wn.synsets(base, wn.NOUN)[:2]
    return any(s.lexname() in {"noun.act", "noun.event"} for s in senses)


TIME_WORDS = re.compile(r"\b(monday|tuesday|wednesday|thursday|friday|saturday|sunday|today|yesterday|morning|night|"
                        r"week|month|year)\b")


def _norm(text: str) -> str:
    text = re.sub(r"\s+\d+(?:[-–]\d+)?$", "", text.strip(" ,.:;'\"-"))     # "Senegal 2-1"
    text = re.sub(r"['’]s?$", "", text)
    text = re.sub(r"^(the|a|an|its|their|his|her|our)\s+", "", text.lower())
    return re.sub(r"\s+", " ", text)


def _entity_of(token):
    doc = token.doc
    for ent in doc.ents:
        if ent.start <= token.i < ent.end:
            return ent
    return None


def _mention(token, options: RoleOptions, role: str) -> str | None:
    """The actor string for a noun token, or None if it cannot be an actor in this role."""
    if token.pos_ == "PRON" or token.like_num:
        return None
    # "Dozens of protesters": the real head is the object of "of".
    if token.lemma_.lower() in QUANTITY_HEADS or token.ent_type_ == "CARDINAL":
        for child in token.children:
            if child.dep_ == "prep" and child.lower_ == "of":
                objects = [c for c in child.children if c.dep_ == "pobj"]
                if objects:
                    return _mention(objects[0], options, role)
        return None
    ent = _entity_of(token)
    if ent is not None and ent.label_ in NON_ACTOR_LABELS:
        return None
    if token.pos_ == "PROPN" or (ent is not None and ent.label_ in NAME_LABELS and token.pos_ != "NOUN"):
        if ent is None:
            span = [t for t in token.subtree if t.dep_ in {"compound", "flat"} or t is token]
            text = " ".join(t.text for t in sorted(span, key=lambda t: t.i))
            return canonical(_norm(text))
        if ent.label_ == "GPE":
            name = _norm(ent.text)
            if name not in country_words() and token.dep_ not in SUBJECTS:
                return None  # a city as a place; a capital as a subject speaks for its government
        return canonical(_norm(ent.text))
    if TIME_WORDS.search(token.text.lower()) or any(TIME_WORDS.search(c.text.lower()) for c in token.children
                                                    if c.dep_ == "compound"):
        return None
    if not options.common_nouns:
        return None
    kind = noun_kind(token.lemma_)
    if kind is None or (kind == "thing" and role == "agent"):
        return None
    words = [t for t in token.subtree if t.i < token.i and t.dep_ in {"compound", "amod", "nmod"}
             and not t.like_num and t.i >= token.i - 3]
    text = " ".join(t.text for t in sorted(words, key=lambda t: t.i)) + " " + token.text
    return canonical(_norm(text.strip()))


def _with_conjuncts(token):
    yield token
    for child in token.children:
        if child.dep_ == "conj":
            yield from _with_conjuncts(child)


def _is_passive(verb, headline: bool = False) -> bool:
    children = {c.dep_ for c in verb.children}
    if "auxpass" in children or "nsubjpass" in children:
        return True
    if headline and verb.tag_ == "VBD" and verb.text.lower().endswith("ed") and not (children & {"dobj", "aux"}) \
            and "nsubj" in children:
        return True     # headline style: "Ex-minister Quispe charged in Lima" is passive
    if verb.tag_ != "VBN":
        return False
    has_aux_have = any(c.dep_ == "aux" and c.lemma_ == "have" for c in verb.children)
    return not has_aux_have and ("agent" in children or "nsubj" in children or verb.dep_ in {"acl", "ROOT", "conj"})


class _Collector:
    def __init__(self, options: RoleOptions) -> None:
        self.options = options
        self.agents: list[str] = []
        self.targets: list[str] = []
        self.headline = False

    def add(self, token, role: str) -> None:
        if token is None:
            return
        for t in _with_conjuncts(token):
            name = _mention(t, self.options, role)
            if name:
                (self.agents if role == "agent" else self.targets).append(name)
            # "Banca Lusa's payment systems": the owner is affected too.
            if role == "target":
                for child in t.children:
                    if child.dep_ == "poss":
                        owner = _mention(child, self.options, role)
                        if owner:
                            self.targets.append(owner)


def _children(token, *deps):
    return [c for c in token.children if c.dep_ in deps]


def _pobj(prep):
    objects = [c for c in prep.children if c.dep_ == "pobj"]
    return objects[0] if objects else None


def _nominal(noun, out: _Collector, agent_hint=None) -> None:
    """Roles inside an event noun: "Iran's seizure of Gulf Star", "attack on the convoy",
    "Djibo convoy attack", "attack by X"."""
    if not out.options.nominal or not is_event_noun(noun.lemma_):
        return
    for child in noun.children:
        if child.dep_ == "poss":
            out.add(child, "agent")
        elif child.dep_ == "compound" and child.pos_ == "NOUN":
            out.add(child, "target")
        elif child.dep_ == "prep":
            obj = _pobj(child)
            if obj is None:
                continue
            if child.lower_ == "by":
                out.add(obj, "agent")
            elif child.lower_ in {"on", "against", "of", "at"}:
                out.add(obj, "target")
    if agent_hint is not None:
        out.add(agent_hint, "agent")


def _predicate(verb, out: _Collector, depth: int = 0) -> None:
    if depth > 3:
        return
    lemma = verb.lemma_.lower()
    opts = out.options
    if verb.pos_ in {"NOUN", "PROPN"}:          # verbless headline: "Iran's seizure of Gulf Star ..."
        _nominal(verb, out)
        for child in _children(verb, "acl", "relcl"):
            _predicate(child, out, depth + 1)
        return
    subjects = _children(verb, "nsubj", "nsubjpass", "csubj")
    objects = _children(verb, "dobj", "attr", "oprd")
    if opts.reporting and lemma in REPORTING:
        for clause in _children(verb, "ccomp", "xcomp", "advcl", "conj"):
            _predicate(clause, out, depth + 1)
        return
    if opts.reporting and lemma in ACCUSING:
        for obj in objects:
            for prep in _children(verb, "prep") + _children(obj, "prep"):
                if prep.lower_ in {"of", "for", "over", "with"}:
                    inner = [c for c in prep.children if c.dep_ in {"pcomp", "pobj"}]
                    for node in inner:
                        if node.pos_ == "VERB":
                            out.add(obj, "agent")
                            for target in _children(node, "dobj"):
                                out.add(target, "target")
                        else:
                            out.add(obj, "agent")
                            _nominal(node, out)
        return
    if opts.reporting and lemma in CLAIMING:
        for obj in objects:
            if is_event_noun(obj.lemma_):
                _nominal(obj, out, agent_hint=subjects[0] if subjects else None)
                return
    passive = opts.passive and _is_passive(verb, headline=out.headline)
    if passive:
        for subj in subjects:
            out.add(subj, "target")
        if verb.dep_ == "acl" and verb.head.pos_ in {"NOUN", "PROPN"}:
            out.add(verb.head, "target")
        for agent in _children(verb, "agent"):
            out.add(_pobj(agent), "agent")
        return
    reversed_roles = False
    defeat = [p for p in _children(verb, "prep") if p.lower_ == "to" and _pobj(p) is not None
              and _pobj(p).lemma_ in {"defeat", "loss"}]
    if opts.reversing and (lemma in REVERSING or defeat):
        for p in defeat:   # "Kenya crash to heavy defeat against Uganda"
            for inner in _children(_pobj(p), "prep"):
                if inner.lower_ in {"against", "to", "by"}:
                    out.add(_pobj(inner), "agent")
                    reversed_roles = True
        for prep in _children(verb, "prep") + [p for o in objects for p in _children(o, "prep")]:
            obj = _pobj(prep)
            if prep.lower_ in {"to", "against"} and obj is not None and obj.lemma_ not in {"defeat", "loss"}:
                out.add(obj, "agent")
                reversed_roles = True
            elif prep.lower_ == "at" and obj is not None and obj.lemma_ == "hand":
                for inner in _children(obj, "prep"):
                    out.add(_pobj(inner), "agent")
                reversed_roles = True
        if reversed_roles:
            for subj in subjects:
                out.add(subj, "target")
            return
    if not objects and opts.reversing:
        # Intransitive: a thing that capsizes or a climber who dies undergoes the event.
        for subj in subjects:
            kind = noun_kind(subj.lemma_) if subj.pos_ == "NOUN" else None
            if kind == "thing" or (lemma in UNACCUSATIVE_PEOPLE) or (
                    kind == "actor" and _is_vehicle(subj) and lemma not in {"hit", "strike", "attack"}):
                out.add(subj, "target")
            else:
                out.add(subj, "agent")
    else:
        for subj in subjects:
            out.add(subj, "agent")
    for obj in objects:
        if is_event_noun(obj.lemma_) and _mention(obj, opts, "target") is None:
            _nominal(obj, out)
        else:
            out.add(obj, "target")
    for prep in _children(verb, "prep") + [p for o in objects for p in _children(o, "prep")]:
        obj = _pobj(prep)
        if obj is None:
            continue
        if prep.lower_ in TARGET_PREPS and prep.lower_ not in {"at"} | ({"on"} if prep.head is verb else set()):
            if obj.ent_type_ not in {"GPE", "LOC", "FAC"} or obj.dep_ in SUBJECTS:
                out.add(obj, "target")
        elif prep.lower_ == "at" and prep.head is verb and noun_kind(obj.lemma_) == "actor":
            out.add(obj, "target")
    for clause in _children(verb, "conj"):
        if clause.pos_ == "VERB":
            _predicate(clause, out, depth + 1)


def _is_vehicle(token) -> bool:
    wn = _wordnet()
    base = wn.morphy(token.lemma_.lower(), wn.NOUN) or token.lemma_.lower()
    for sense in wn.synsets(base, wn.NOUN)[:3]:
        if sense.lexname() == "noun.artifact" and set(sense.closure(lambda s: s.hypernyms())) & _vehicle_roots():
            return True
    return False


def repair_headline(text: str):
    """spaCy often reads a headline verb as a plural noun ("Armenia rejects claim", "Bank of
    Portugal fines Banca Lusa"). When the parse has no verb at all, rewrite the first such word
    as "will <verb>" and parse again; the roles of "will reject" are those of "rejects"."""
    doc = parse(text)
    if any(t.dep_ == "ROOT" and t.pos_ in {"VERB", "AUX"} for t in doc):
        return doc
    wn = _wordnet()
    first_verb = min([t.i for t in doc if t.pos_ == "VERB"], default=len(doc))
    for token in doc:
        if token.i >= first_verb:
            break
        if token.i == 0 or token.tag_ not in {"NNS", "VBZ", "NNPS"} or not token.text.islower():
            continue
        if doc[token.i - 1].pos_ not in {"PROPN", "NOUN"}:
            continue
        lemma = wn.morphy(token.text, wn.VERB)
        if not lemma:
            continue
        candidate = parse(text[:token.idx] + "will " + lemma + text[token.idx + len(token.text):])
        if any(t.dep_ == "ROOT" and t.pos_ == "VERB" for t in candidate):
            return candidate
    return doc


def sentence_roles(text: str, options: RoleOptions = NM018, headline: bool = False) -> tuple[list[str], list[str]]:
    doc = repair_headline(text) if headline and options.passive else parse(text)
    out = _Collector(options)
    out.headline = headline
    for sent in doc.sents:
        root = sent.root
        _predicate(root, out)
        break  # the main clause of the first sentence only
    return out.agents, out.targets


def first_sentence(excerpt: str) -> str:
    parts = re.split(r"(?<=[.!?])\s+(?=[A-Z])", excerpt.strip())
    sentence = parts[0] if parts else ""
    return re.sub(r"^[A-Z][A-Z .,'()-]+\s+(?:\([^)]*\)\s+)?[-–—]\s+", "", sentence)  # drop a wire dateline


def extract_roles(title: str, excerpt: str = "", options: RoleOptions = NM018) -> Roles:
    agents, targets = sentence_roles(title, options, headline=True)
    if options.excerpt and excerpt and (not agents or not targets):
        more_agents, more_targets = sentence_roles(first_sentence(excerpt), options)
        if not agents:
            agents = more_agents
        if not targets:
            targets = more_targets
    agent_set, target_set = set(agents), set(targets)
    return Roles(agent_set, target_set - agent_set)


def same_actor(a: str, b: str) -> bool:
    """Equal after normalisation, or one is a word-boundary suffix of the other
    ("nigerian navy" and "navy")."""
    a, b = _norm(a), _norm(b)
    if not a or not b:
        return False
    return a == b or a.endswith(" " + b) or b.endswith(" " + a)


def overlap(a: set[str], b: set[str]) -> bool:
    return any(same_actor(x, y) for x in a for y in b)


def same_head(a: str, b: str) -> bool:
    """Looser match for pair features: the same head word ("army helicopter", "military helicopter")."""
    a, b = _norm(a), _norm(b)
    return bool(a) and bool(b) and a.split()[-1] == b.split()[-1]


def head_overlap(a: set[str], b: set[str]) -> bool:
    return any(same_head(x, y) for x in a for y in b)
