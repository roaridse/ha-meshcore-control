# Meshcore Control for Home Assistant

## Hva

In Marketplace (HACS) integrasjon for Meshcore, hvor en kan fjernstyre huset
med kommandoer sendt som direktemeldinger gjennom meshcore-nettet. Når
automasjonen er utført ønskes det et svar om at det er utført og status. 
En bør også kunne sende statusforespørsler, og da få korte og konsise svar
om status på entitetene en spør om. 

## Hvordan 

Dependency: Installert meshcore-ha modul i home assistant fra https://github.com/meshcore-dev/meshcore-ha

Ønsker en konfigurasjonsside i Home Assistant hvor en kan velge hvilke
Companion-nodes som får lov til å kjøre kommandoer (enten velge de som er
kjente i nettverket fra listen, eller legge til en manuelt basert på public
key) 

Deretter ønsker jeg et greit gui, hvor en kan velge navn på kommandoer, og
hva de gjør (slå av og på lys, toggle, sjekke status etc) , og gjerne kunne
gruppere flere lys. 

Det skal ikke bare være avgrenset til lys, en må også kunne slå av og på
andre ting. 

En bør også ha en del hvor en kan sette opp varsler, f.eks at en velger en
temperatursensor, og da en grense (f.eks over 30 grader) så sendes en
melding til en eller flere av companionene som har tilgang på systemet. 
Temperatursensor er et forslag, men kan også være om en bryter er slått på,
etc. 

Jeg ser for meg at alt går som direktemeldinger som er lesbare, som f.eks:

!lys hovedetasje => viser status
!lys hovedetasje on => slår på lys, og gir tilbakemelding om status
!lys alle off => slår av alle lys i huset

Hvordan en kan gruppere dem, og enkeltvis - det er jeg usikker på, men er
åpen for forslag. 

En bør kunne få en hjelpemeny med !hjelp , og så få en liste over gyldige
kommandoer, samt f.eks !hjelp lys , så får en opp liste over lysene/gruppene
vi har definer opp som tilgjengelige for Meshcore styring. 

Det KAN være en tanke å ha en egen kommando for å restarte home assistant
dersom noe annet har gått gale på systemet og den ikke er tilgjengelig på
nett.. 

## Utseende

Jeg ser for meg dette som en egen side, gjerne med at den kommer opp som
eget valg på menyen til venstre dersom en har tilgang, som viser en grei
oversikt over companions som har tilgang, funksjoner og varsler. Gjerne også
vise når og hvem som trigget noe sist.


## Språk

Jeg skriver Norsk her, om den kan være på norsk og engelsk hadde det vært en
fordel - og at andre evt kan bidra med andre språk. hvis ikke så blir
integrasjonen på engelsk!


## Eksempel på Proof Of Concept automasjon som jeg laget og fungerte: 

```
alias: MeshCore – veksle stuelyset
triggers:
  - trigger: event
    event_type: meshcore_message
    event_data:
      message_type: direct
      pubkey_prefix: <pubkey prefix>
      message: '!light stue toggle'
conditions:
  - condition: template
    value_template: '{{ not (trigger.event.data.outgoing | default(false)) }}'
actions:
  - variables:
      expected_state: '{{ ''off'' if is_state(''light.stue_nede_spot_ytter'', ''on'') else ''on'' }}'
  - action: light.toggle
    target:
      entity_id: light.stue_nede_spot_ytter
  - wait_template: '{{ is_state(''light.stue_nede_spot_ytter'', expected_state) }}'
    timeout: '00:00:05'
    continue_on_timeout: true
  - action: meshcore.send_message
    data:
      pubkey_prefix: '{{ trigger.event.data.pubkey_prefix }}'
      message: |-
        {% if wait.completed %}
          Stuelyset er {{ 'på' if expected_state == 'on' else 'av' }}.
        {% else %}
          Sendte kommandoen, men HA fikk ikke bekreftet ny tilstand innen 5 sekunder.
        {% endif %}
mode: single
```


