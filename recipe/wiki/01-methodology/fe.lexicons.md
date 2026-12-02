---
type: methodology
title: fe.lexicons — FE domain lexicons (verbatim)
tags: [pipeline/methodology, pipeline/fe]
status: in-progress
updated: 2026-06-05
---

# `fe.lexicons.md` — domain lexicons for [[fe.methodology]]

> Companion file of [[fe.methodology]]. It carries the **two domain lexicons** used by the REELS/TikTok
> text builder — **verbatim**. Per [[CLAUDE]] §7 they are **recipe, not fitted values**: domain
> knowledge (like stopword or public-holiday lists), copied as is and **not re-derived** from the
> new dataset. They live here in `wiki/` because the pipeline at runtime reads **only `wiki/`, never `raw/`**
> ([[CLAUDE]] §2): the FE text builder copies these literals directly. Distilled verbatim from the
> manual NLP notebook (not included in this repository).

## 1. `sponsored_tags` — blacklist of disclosure / advertising hashtags
Used by **`n_of_not_adv_hashtags`** (REELS): extract `#\w+` from the lowercased caption, keep only the
tags **not** present in this set, count them (`organic_tags = [t for t in all_tags if t not in sponsored_tags]`).
246 entries (EN/IT/DE/FR/ES/PT + platform formats + creator economy + transparency). The wildcard patterns
commented out at the end are **inactive** in the reference recipe (exact set-membership match) —
kept verbatim for documentation.

```python
    sponsored_tags = {

    # ── Core Disclosure (English) ─────────────────────────────────────────────
    '#ad',
    '#ads',
    '#adv',
    '#advert',
    '#advertisement',
    '#advertising',
    '#sponsored',
    '#sponsoredby',
    '#sponsoredcontent',
    '#sponsoredpost',
    '#sponsorship',
    '#paid',
    '#paidpartnership',
    '#paidsponsorship',
    '#paidcollaboration',
    '#paidpromotion',
    '#paidadvertisement',
    '#paidcontent',
    '#paidad',
    '#promotion',
    '#promotionalcontent',
    '#promo',
    '#promoad',

    # ── Partnership & Collaboration ───────────────────────────────────────────
    '#partner',
    '#partners',
    '#brandpartner',
    '#brandpartnership',
    '#officialpartner',
    '#mediapartner',
    '#collab',
    '#collaboration',
    '#collabwith',
    '#inpartnership',
    '#inpartnershipwith',
    '#incollaborationwith',
    '#workingwith',
    '#workedwith',
    '#inassociationwith',
    '#poweredby',
    '#presentedby',
    '#createdwith',
    '#madewith',
    '#madetogether',
    '#alongside',

    # ── Ambassador & Brand Rep ────────────────────────────────────────────────
    '#ambassador',
    '#brandambassador',
    '#officialambassador',
    '#globalambassador',
    '#brandrepresentative',
    '#brandrep',
    '#brandadvocate',
    '#brandmuse',
    '#brandface',
    '#teamambassador',
    '#loyaltypartner',
    '#loyaltyambassador',

    # ── Gifted & PR ───────────────────────────────────────────────────────────
    '#gifted',
    '#giftedby',
    '#giftedproduct',
    '#gifteditem',
    '#giftedpost',
    '#giftedcollaboration',
    '#supplied',
    '#suppliedby',
    '#prgift',
    '#prsample',
    '#prpackage',
    '#prproduct',
    '#prbox',
    '#prhaul',
    '#prreview',
    '#pressreview',
    '#presssample',
    '#pressgift',
    '#productgift',
    '#complimentary',
    '#complimentarygift',
    '#complimentaryproduct',
    '#complimentaryservice',
    '#freebie',
    '#freebies',
    '#freegift',
    '#freesample',
    '#freeproduct',
    '#productprovided',
    '#providedby',
    '#sentforreview',
    '#senttome',
    '#sentbyBrand',
    '#giftedbybrand',
    '#receivedforfree',
    '#receivedfortest',
    '#reviewproduct',

    # ── Affiliation & Commission ──────────────────────────────────────────────
    '#affiliate',
    '#affiliatelink',
    '#affiliatepartner',
    '#affiliatemarketing',
    '#affiliatedpost',
    '#affiliated',
    '#commissionearned',
    '#commissionsearned',
    '#earnedcommission',
    '#affiliatecommission',
    '#referral',
    '#referrallink',
    '#referralcode',
    '#referralpartner',
    '#earnedbyposting',
    '#discountcode',
    '#promocode',
    '#couponcode',
    '#codepartner',

    # ── Hosted / Event ────────────────────────────────────────────────────────
    '#hostedby',
    '#hostedevent',
    '#guestof',
    '#invitedby',
    '#invitedevent',
    '#presstrip',
    '#pressvisit',
    '#pressevent',
    '#brandtrip',
    '#brandhosted',
    '#brandexperience',
    '#hostedtrip',
    '#mediatrip',
    '#mediaevent',
    '#mediainvite',
    '#complimentarytrip',
    '#complimentarystay',
    '#complimentaryexperience',
    '#giftedhostel',
    '#giftedhotel',
    '#giftedstay',
    '#giftedflight',
    '#giftedtravel',
    '#giftedevent',

    # ── German Disclosure (Werbung / Anzeige) ─────────────────────────────────
    '#werbung',
    '#anzeige',
    '#bezahltekooperation',
    '#kooperation',
    '#koop',
    '#produktkauf',
    '#produktplatzierung',
    '#gesponsert',
    '#gesponsertevon',
    '#kooperationsmitarbeit',
    '#werbepartner',
    '#bezahltwerbung',
    '#werbepost',
    '#eigenwerbung',
    '#anzeigenpost',

    # ── French Disclosure ─────────────────────────────────────────────────────
    '#publicité',
    '#publicite',
    '#pub',
    '#sponsorisé',
    '#sponsorise',
    '#partenariat',
    '#encollaborationavec',
    '#enpartenariatavec',
    '#contenucommercial',
    '#contenusponsporisé',
    '#payé',
    '#payépour',

    # ── Italian Disclosure ────────────────────────────────────────────────────
    '#pubblicità',
    '#pubblicita',
    '#sponsorizzato',
    '#incollaborazionecon',
    '#inpartnershipcon',
    '#incontenutocommerciale',
    '#contenutosponsorizzato',
    '#partnership',
    '#collaborazione',
    '#adv',
    '#postosponsored',
    '#regalato',
    '#prodottoricevuto',
    '#prodottofornito',
    '#fornitoda',
    '#cedutoinprova',

    # ── Spanish Disclosure ────────────────────────────────────────────────────
    '#publicidad',
    '#patrocinado',
    '#colaboracion',
    '#colaboracionpagada',
    '#contenidopatrocinado',
    '#encolaboracioncon',
    '#embajador',
    '#embajadorde',
    '#regalado',
    '#productorecibido',

    # ── Portuguese Disclosure ─────────────────────────────────────────────────
    '#publicidade',
    '#patrocinado',
    '#parceria',
    '#emcolaboracao',
    '#conteudopago',
    '#embaixador',
    '#presenteado',
    '#produtorecebido',

    # ── Platform-Specific Formats ─────────────────────────────────────────────
    '#instagrampartner',
    '#instagramad',
    '#instagramads',
    '#facebookad',
    '#facebookads',
    '#tiktokpartner',
    '#tiktokcreator',
    '#youtubepartner',
    '#youtubead',
    '#twitterad',
    '#linkedinpartner',

    # ── Creator Economy & Influencer Marketing ────────────────────────────────
    '#influencer',
    '#influencermarketing',
    '#influencerpartnership',
    '#influencercollaboration',
    '#creatorpartnership',
    '#creatorcollaboration',
    '#contentcreator',
    '#brandedcontent',
    '#brandcontent',
    '#contentcollaboration',
    '#creatorprogram',
    '#ugccreator',
    '#ugccollaboration',
    '#ugcpartner',
    '#nanoinfluencer',
    '#microinfluencer',
    '#macroinfluencer',

    # ── Transparency & Ethics Flags ───────────────────────────────────────────
    '#disclosure',
    '#fulldisclosure',
    '#transparency',
    '#ethicaldisclosure',
    '#ftcdisclosure',
    '#asadisclosure',       # Australian Standards
    '#capisclosure',        # Canadian Standards
    '#icosdisclosure',      # UK ICO Standards
    '#notsponsored',        # negative disclosure (organic content)
    '#notanad',
    '#notadvertising',
    '#organic',
    '#myownopinion',
    '#honestopinion',
    '#honesttreview',
    '#genuinereview',
    '#notpaidfor',
    '#purchasedmyself',
    '#boughtmyself',
    '#notaffiliate',
    '#noaffiliate',

    # ── Wildcards / Pattern-Based (regex-style) ───────────────────────────────
    # Use with re.compile() instead of exact match:
    # r'#ad\b',             matches #ad but not #admin
    # r'#adv\w*',           matches #adv, #advert, #advertisement
    # r'#sponsor\w*',       matches #sponsored, #sponsoredby, #sponsorship
    # r'#collab\w*',        matches #collab, #collaboration, #collabwith
    # r'#gifted\w*',        matches #gifted, #giftedby, #giftedpost
    # r'#paid\w*',          matches #paid, #paidpartnership, #paidcontent
    # r'#partner\w*',       matches #partner, #partnership, #partnerpost
    # r'#affiliate\w*',     matches #affiliate, #affiliatelink, #affiliatemarketing
    # r'#ambassador\w*',    matches #ambassador, #brandambassador
    # r'#werbung\w*',       matches #werbung, #werbepartner
    # r'#promo\w*',         matches #promo, #promotion, #promocode
    # r'#pr\w+',            matches #prgift, #prpackage, #presssample
    # r'#brand\w*',         matches #brandpartner, #brandambassador, #brandtrip
    # r'#contenuto\w*',     matches Italian content CTAs
    # r'#contenido\w*',     matches Spanish content CTAs
    # r'#contenu\w*',       matches French content CTAs
    # r'#publicid\w*',      matches Spanish/Portuguese pub disclosures
    # r'#publicité?\w*',    matches French pub disclosures
    # r'#pubblicità?\w*',   matches Italian pub disclosures
}
```

## 2. `cta_keywords_it` — call-to-action regex patterns
Used by **`cta_count`** / **`has_cta_in_caption`** (REELS):
`len(re.findall('|'.join(cta_keywords_it), cleaned_caption_it, flags=re.IGNORECASE))`. 373 regex patterns
(Italian CTA families: engagement, traffic/sales, discounts, navigation, link/bio, retention,
lead-gen, FOMO, etc.).

```python
    cta_keywords_it = [
    # ── Lista originale ───────────────────────────────────────────────────────
    r'\bclicca\b',
    r'\bclicca (qui|sotto|sul link|il link|qua)\b',
    r'\bscopri\b',
    r'\bscopri (di più|come|perché|cosa|tutto)\b',
    r'\bcommenta\b',
    r'\bcommenta (qui|sotto|con|questo)\b',
    r'\bscrivilo nei commenti\b',
    r'\bfammi sapere\b',
    r'\bfammelo sapere\b',
    r'\blink in bio\b',
    r'\bsalva\b',
    r'\bsalva (questo|il|post|reel|video|per dopo)\b',
    r'\bcondividi\b',
    r'\bcondividi (con|nelle|questo|il)\b',

    # ── Coinvolgimento & Engagement ───────────────────────────────────────────
    r'\btagga\b',
    r'\btagga (un amico|una persona|qualcuno|chi|il tuo)\b',
    r'\btagga (2|due|tre|3) amici\b',
    r'\bdì la tua\b',
    r'\bdimmi la tua\b',
    r'\bdimmi (cosa|come|se|la tua)\b',
    r'\bcosa ne pens\w*\b',
    r'\bcosa ne dite\b',
    r'\bcosa (pensi|pensate|ne pensi)\b',
    r'\bmetti (un )?like\b',
    r'\bmetti like\b',
    r'\bcommenta\b',
    r'\brispondi nei commenti\b',
    r'\brispond\w+ (qui|nei commenti|sotto)\b',
    r'\bscrivimi\b',
    r'\bscrivici\b',
    r'\bdoppio tap\b',                          # double tap
    r'\bdoppio tap se\b',                       # conditional double tap
    r'\bmetti ❤️ se\b',                          # emoji-based like CTA
    r'\bpremi (il )?cuore\b',                   # press the heart
    r'\bvota\b',                                # vote
    r'\bsondaggio\b',                           # poll
    r'\brispondi al sondaggio\b',               # respond to poll
    r'\bpartecipa al sondaggio\b',              # participate in poll
    r'\bscegli\b',                              # choose (binary poll)
    r'\ba o b\b',                               # A or B poll
    r'\bquale preferisci\b',                    # which do you prefer
    r'\bsei d\'?accordo\b',                     # do you agree
    r'\bsi o no\b',                             # yes or no
    r'\bvero o falso\b',                        # true or false
    r'\bcontroversi\w*\b',                      # controversial (discussion bait)
    r'\bdi\' la verità\b',                      # tell the truth
    r'\bconfessa\b',                            # confess
    r'\bmandami un dm\b',                       # send me a DM
    r'\bscrivimi in dm\b',                      # write me in DM
    r'\bscrivimi in privato\b',                 # write me privately
    r'\bscrivimi un messaggio\b',               # write me a message
    r'\brispondi a questo reel\b',              # reply to this reel
    r'\busat[ao] anche da voi\b',               # "you use it too?" UGC trigger
    r'\bquante volte\b',                        # how many times (engagement)
    r'\bquanto spesso\b',                       # how often (engagement)

    # ── Traffico & Vendite ────────────────────────────────────────────────────
    r'\bacquista ora\b',
    r'\bacquista (subito|oggi|il|questo)\b',
    r'\bcompra (ora|subito|adesso|il)\b',
    r'\bordina (ora|subito|adesso)\b',
    r'\bshop online\b',
    r'\bvisita il sito\b',
    r'\bvisita (il|il nostro|il mio) sito\b',
    r'\bvisita (il|lo) store\b',
    r'\bvisita (la |il )?(pagina|profilo|negozio|shop)\b',
    r'\biscr\w+\b',                             # iscriviti / iscrivetevi
    r'\bregistrati\b',
    r'\bregistrati (ora|subito|gratis|gratuitamente)\b',
    r'\bcrea (un |il tuo )?account\b',
    r'\baccedi\b',
    r'\bentra\b',
    r'\bcodice sconto\b',
    r'\bcodice promo\b',
    r'\bcodice:?\s?\w+\b',
    r'\busa il codice\b',
    r'\binserisci il codice\b',
    r'\bpromo code\b',
    r'\blink affiliato\b',
    r'\blink sponsorizzato\b',
    r'\bin collaborazione con\b',              # sponsored/collab disclosure
    r'\bpagato per\b',                         # paid partnership
    r'\bpartnership\b',

    # ── Sconti & Offerte ──────────────────────────────────────────────────────
    r'\bapprofitta\b',
    r'\bapprofitta (di|dell|della|del)\b',
    r'\bapprofitta (ora|subito|adesso)\b',
    r'\bofferta (limitata|esclusiva|speciale)\b',
    r'\bsconto\b',
    r'\bsconto (del|di|esclusivo|limitato)\b',
    r'\bsaldi\b',
    r'\bflash sale\b',
    r'\bpromozione\b',
    r'\bpromozione (in corso|limitata|speciale)\b',
    r'\bpromo\b',
    r'\bpromo (valida|attiva|in corso|fino al)\b',
    r'\bspedizione gratuita\b',
    r'\bspedizione gratis\b',
    r'\bgratis\b',
    r'\bomaggio\b',
    r'\bfino (a )?esaurimento scorte\b',
    r'\bultime (unità|disponibilità|scorte|ore)\b',
    r'\bpochi (pezzi|rimasti|disponibili)\b',
    r'\bfinisce (oggi|presto|domani|stasera)\b',
    r'\bscade (oggi|presto|domani|stasera)\b',
    r'\bultim[oi] giorn[oi]\b',
    r'\bultim\w+ ore\b',
    r'\bnon perdere (l\'?occasione|l\'?offerta|questa promo)\b',
    r'\bprezz[oi] (speciale|limitato|esclusivo)\b',
    r'\bpaghi (meno|di meno|il minimo)\b',
    r'\brisparmia\b',
    r'\brisparmia (ora|subito|con)\b',
    r'\bcashback\b',
    r'\brimborso\b',
    r'\bpagamento rateale\b',
    r'\bpaga (in rate|a rate)\b',
    r'\besclusivo per\b',
    r'\bper (i|le) prime? \d+\b',              # for the first X people
    r'\bedizione limitata\b',
    r'\bquantità limitata\b',

    # ── Navigazione & Lettura ─────────────────────────────────────────────────
    r'\bleggi la caption\b',
    r'\bleggi tutto\b',
    r'\bleggi (di più|sotto|la descrizione)\b',
    r'\bsfoglia\b',
    r'\bsfoglia la gallery\b',
    r'\bsfoglia le foto\b',
    r'\bsfoglia (il|le) carousel\b',
    r'\bvai nelle storie\b',
    r'\bguarda (il )?video\b',
    r'\bguarda (fino alla fine|tutto il video|il reel)\b',
    r'\bguarda le storie\b',
    r'\bvai alle storie\b',
    r'\bcontrolla le storie\b',
    r'\btocca il link\b',                      # tap the link (mobile)
    r'\btocca (qui|questo|il)\b',              # tap here (mobile)
    r'\bpremi (il link|qui|questo)\b',         # press the link
    r'\bespandi la caption\b',                 # expand caption
    r'\bapri la caption\b',                    # open caption
    r'\bvedi (altro|di più|tutto)\b',          # see more
    r'\bscorri (su|giù|a destra|a sinistra)\b',# scroll up/down/left/right
    r'\bscorri per\b',                         # swipe/scroll for
    r'\bguarda il tutorial\b',                 # watch the tutorial
    r'\bguarda come\b',                        # watch how

    # ── Info & Scoperta ───────────────────────────────────────────────────────
    r'\bscopri di più\b',
    r'\bscopri (come|perché|cosa|il segreto)\b',
    r'\btutto quello che devi sapere\b',
    r'\bleggi tutto\b',
    r'\besplo\w+\b',                           # esplora / esplorate
    r'\bscopri la verità\b',
    r'\bsvela\w*\b',                           # svela / sveliamo
    r'\brivela\w*\b',                          # rivela / rivelo
    r'\bho scoperto che\b',
    r'\bnon sapevi che\b',
    r'\bhai mai sentito (parlare di|di)\b',
    r'\blo sapevi\??\b',
    r'\bquanti sanno che\b',
    r'\bsegreto\b',
    r'\btrick\b',
    r'\btrucc[oi]\b',
    r'\bconsiglio\b',
    r'\bconsig\w+ (utile|importante|prezioso)\b',
    r'\bguida completa\b',
    r'\btutorial\b',
    r'\bspiegazione\b',
    r'\bcome funziona\b',
    r'\bcome si fa\b',
    r'\bpasso dopo passo\b',                   # step by step
    r'\bstep by step\b',

    # ── Link & Bio ────────────────────────────────────────────────────────────
    r'\blink in bio\b',
    r'\blink in descrizione\b',
    r'\blink nelle storie\b',
    r'\blink (è|è in|in|al)\b',
    r'\bil link (è|si trova|è in)\b',
    r'\btrovi il link\b',
    r'\bvai al sito\b',
    r'\bvai (alla |al )?(pagina|sito|profilo|store)\b',
    r'\bclicca (qui|sotto|sul link)\b',
    r'\bclicca il link\b',
    r'\bsegui il link\b',
    r'\bapri il link\b',
    r'\btutte le info (in|al|nella|sul)\b',
    r'\btutti i dettagli (in|al|nella|sul)\b',
    r'\bmaggiori info\b',
    r'\bper info\b',
    r'\bper (ulteriori )?informazioni\b',
    r'\bcontattaci\b',
    r'\bcontattami\b',
    r'\brichied[i]\b',                         # richiedi info
    r'\brichiest[ae]\b',

    # ── Retention & Seguito ───────────────────────────────────────────────────
    r'\bseguimi\b',
    r'\bseguitemi\b',
    r'\bsegui (il|la|questo|questo account)\b',
    r'\battiva le notifiche\b',
    r'\battiva la campanella\b',
    r'\bpremi la campanella\b',
    r'\bnon perdere (i prossimi|i miei|i nostri) (video|reel|contenuti|post)\b',
    r'\bci vediamo (nel prossimo|al prossimo|presto)\b',
    r'\brestaci?  sintonizzat[oi]\b',
    r'\bstay tuned\b',
    r'\bprossimamente\b',
    r'\btorna a trovarci\b',
    r'\btorna (domani|presto|ogni giorno)\b',
    r'\bnuovi contenuti\b',
    r'\bcontenuti ogni (giorno|settimana|lunedì)\b',

    # ── YouTube / Video-Specifico ─────────────────────────────────────────────
    r'\bguarda fino alla fine\b',
    r'\bnon andare via\b',
    r'\baspetta la fine\b',
    r'\bil finale ti sorprenderà\b',
    r'\bguarda tutto\b',
    r'\bguarda il prossimo video\b',
    r'\bguarda la playlist\b',
    r'\biscriviti al canale\b',
    r'\biscriviti (per non perdere|e attiva)\b',
    r'\bmetti like e iscriviti\b',             # like and subscribe
    r'\bcommenta e iscriviti\b',

    # ── Community & Social ────────────────────────────────────────────────────
    r'\bunisciti\b',
    r'\bunisciti (alla|al|alla nostra|al nostro)\b',
    r'\bentra (nella|nel|nella nostra|nel nostro)\b',
    r'\bfai parte (della|del|della nostra)\b',
    r'\bpartecipa\b',
    r'\bpartecipa (al|alla|al nostro)\b',
    r'\bcommunity\b',
    r'\bgruppo (facebook|telegram|whatsapp)\b',
    r'\bcanale telegram\b',
    r'\bgruppo telegram\b',
    r'\bcanale whatsapp\b',
    r'\bpartecipa al (contest|giveaway|concorso)\b',
    r'\bconcorso\b',
    r'\bgiveaway\b',
    r'\bsortegg[io]\b',
    r'\bvinci\b',
    r'\bvinci (un|una|il|la)\b',
    r'\bin palio\b',
    r'\bpremi in palio\b',
    r'\bper vincere\b',
    r'\busa (il|l\'?|il nostro) hashtag\b',
    r'\busa #\w+\b',                           # use hashtag CTA
    r'\bpubblica (con|usando|con il tag)\b',    # UGC CTA
    r'\bcondividi la tua (foto|storia|esperienza)\b', # UGC CTA
    r'\bmostraci\b',                           # show us
    r'\bmostraci (la tua|il tuo|come)\b',
    r'\btaggaci\b',                            # tag us
    r'\btaggaci (nelle|nelle tue|nella)\b',
    r'\bmenzionaci\b',                         # mention us
    r'\bsfida\b',                              # challenge
    r'\baccetta la sfida\b',
    r'\btrend\b',
    r'\bprova (anche tu|questo|a fare)\b',      # try it yourself

    # ── Lead Generation ───────────────────────────────────────────────────────
    r'\bscarica\b',
    r'\bscarica (ora|gratis|il|la|gratuitamente)\b',
    r'\bdownload\b',
    r'\bdownload (gratuito|gratis|ora)\b',
    r'\btotalmente gratuito\b',
    r'\bgratis\b',
    r'\baccedi (gratis|gratuitamente|ora|al)\b',
    r'\bottienigratis\b',
    r'\brichied[i] gratis\b',
    r'\brichied[i] (la|il|un|una) (guida|ebook|pdf|checklist|kit)\b',
    r'\bebook (gratuito|gratis)\b',
    r'\bguida (gratuita|gratis)\b',
    r'\bchecklist\b',
    r'\bwebinar\b',
    r'\bworkshop\b',
    r'\bevento\b',
    r'\bprenotati\b',
    r'\bprenota (il tuo |un )?(posto|appuntamento|call|consulenza)\b',
    r'\bprenota (ora|subito|gratis)\b',
    r'\bprenota una (chiamata|consulenza|sessione|demo)\b',
    r'\brichied[i] una (demo|consulenza|chiamata|sessione)\b',
    r'\bfissa (un appuntamento|una call|una consulenza)\b',
    r'\bcandidati\b',
    r'\bcandidati (ora|subito|per)\b',
    r'\bapplica (ora|subito|per)\b',
    r'\brichiedi (un preventivo|info|maggiori info)\b',
    r'\bpreventivo (gratuito|gratis)\b',
    r'\bprova (gratis|gratuita|gratuitamente|il)\b',
    r'\bperiodo di prova\b',
    r'\bprova gratuita\b',
    r'\binizia (la prova|gratuitamente|ora|il percorso)\b',
    r'\bsblocca\b',
    r'\bsblocca (l\'?accesso|il contenuto|il corso|il pdf)\b',
    r'\baccedi al corso\b',
    r'\biscriviti al corso\b',
    r'\bcorso (gratuito|gratis|online)\b',

    # ── Email & Newsletter ────────────────────────────────────────────────────
    r'\biscriviti alla newsletter\b',
    r'\biscriviti (alla|alla nostra) (newsletter|mailing list|lista)\b',
    r'\biscriviti per ricevere\b',
    r'\binserisci (la|la tua) email\b',
    r'\binvia (la|la tua) email\b',
    r'\blascia (la|la tua) email\b',
    r'\bricevi (aggiornamenti|novità|offerte|sconti) via email\b',
    r'\binviaci (un messaggio|una email|un dm)\b',
    r'\bscrivici (un messaggio|una email|in dm)\b',
    r'\bmandaci (un dm|un messaggio)\b',
    r'\bcontattaci (in dm|via email|al)\b',

    # ── FOMO & Urgenza ────────────────────────────────────────────────────────
    r'\bnon aspettare\b',
    r'\bnon perdere tempo\b',
    r'\bfai in fretta\b',
    r'\bsbrigati\b',
    r'\baffrettati\b',
    r'\bil tempo stringe\b',
    r'\bultima occasione\b',
    r'\bultima chiamata\b',
    r'\bnon lasciarti sfuggire\b',
    r'\bnon fartelo sfuggire\b',
    r'\bprima che (finisca|sia tardi|scada)\b',
    r'\bsi sta esaurendo\b',
    r'\bsta per finire\b',
    r'\bposti (sono )?limitati\b',
    r'\bi posti si stanno esaurendo\b',
    r'\bnon rimangono molti posti\b',
    r'\bavailable solo (per|fino al|oggi)\b',
    r'\bper un (periodo|tempo) limitato\b',
    r'\bvalido (fino al|solo per|ancora per)\b',
    r'\bofferta valida\b',
    r'\bscadenza\b',

    # ── Umorismo, Storytelling & Pattern Interrupt ────────────────────────────
    r'\baspetta la fine\b',
    r'\bguarda cosa succede\b',
    r'\bnon ci crederai\b',
    r'\bti sorprenderà\b',
    r'\bresterei scioccato\b',
    r'\bti cambierà la vita\b',
    r'\bnessuno lo dice\b',
    r'\bho sbagliato tutto\b',
    r'\bconfessione\b',
    r'\bla verità su\b',
    r'\bnon dire che non ti ho avvisato\b',
    r'\bsalva prima che sparisca\b',
    r'\bmandalo a qualcuno che\b',              # send to someone who...
    r'\bcondividi se anche tu\b',               # share if you too
    r'\bchi di voi\b',                          # who among you
    r'\bti sei mai chiesto\b',                  # have you ever wondered
    r'\bhai mai provato\b',                     # have you ever tried
    r'\bquante volte ti è capitato\b',          # how many times has this happened
    r'\banche tu\??\b',                         # you too?
    r'\bmi sbaglio\b',                          # am I wrong?
    r'\bnon sono l\'?unico\b',                  # I'm not the only one

    # ── Formato Carousel & Gallery ────────────────────────────────────────────
    r'\bscorri per vedere (tutto|di più|le foto|i risultati)\b',
    r'\bfoto \d+ di \d+\b',                     # photo X of Y
    r'\bslide \d+\b',                           # slide X
    r'\bvai alla (prossima|ultima|prima) slide\b',
    r'\bguarda le slide\b',
    r'\bcarousel\b',
    r'\bsfoglia tutto il carousel\b',
    r'\bscorri fino alla fine\b',
    r'\bnon fermarti alla prima foto\b',

    # ── Hashtag & SEO Caption ─────────────────────────────────────────────────
    r'\busa (il|questo|il nostro) hashtag\b',
    r'\bseguici con\b',
    r'\bseguici (su|con il|con)\b',
    r'\btrova (ci|altri contenuti) su\b',
    r'\bseguici su (instagram|tiktok|youtube|facebook|linkedin)\b',
    r'\btrovi (altri|tutti i|i nostri) (contenuti|video|reel) su\b',
    r'\banche su (instagram|tiktok|youtube|facebook)\b',

    # ── Partnership & Collaborazioni ──────────────────────────────────────────
    r'\bin collaborazione con\b',
    r'\bin partnership con\b',
    r'\bsponsorizzato da\b',
    r'\bin esclusiva con\b',
    r'\bgrazie a\b',
    r'\bcollab\w*\b',                           # collab / collaboration
    r'\bgifted\b',                              # gifted post disclosure
    r'\bad\b',                                  # advertisement disclosure
    r'\bpaid partnership\b',
    r'\bambasciator[ei]\b',                     # brand ambassador
    r'\bbrand ambassador\b',

    # ── Contenuto Ricorrente & Serie ──────────────────────────────────────────
    r'\bpuntata \d+\b',                         # episode X
    r'\bparte \d+\b',                           # part X
    r'\bpart \d+\b',
    r'\bepisodio \d+\b',                        # episode X
    r'\bcontinua\w* nella prossima\b',
    r'\bsegui la serie\b',
    r'\bprossim[ao] (video|reel|parte|episodio)\b',
    r'\btorna (ogni|tutti i) (lunedì|martedì|mercoledì|giovedì|venerdì|sabato|domenica)\b',
    r'\bappuntamento (ogni|tutti i)\b',
    r'\bcome promesso\b',                       # as promised (callback CTA)
    r'\bcome richiesto\b',                      # as requested (UGC callback)
    r'\bcome avete chiesto\b',
]
```

## Deploy notes
- **Verbatim, do not re-derive** ([[CLAUDE]] §7): linguistic domain knowledge, not fitted values
  (≠ coefficients / hyperparameters / scaling / encoding).
- Text language: `sponsored_tags` operates on hashtags (already multilingual, language-agnostic);
  `cta_keywords_it` is **Italian** → applied to `cleaned_caption_it` (cleaned IT, provided as input).
- Updatable only as a **recipe revision** (new domain tags/keywords), tracked in the vault log,
  **not** as an automatic adaptation to the dataset (≠ [[adaptive-binding]]).
