"""SUBSTANTIVE. Decision rights, knowledge boundaries and contracts for Atlantic researchers."""

QUESTION = ("Do longer gaps between oceanic position reports hurt ten-minute-ahead horizontal "
            "forecasting more on a turning flight profile than a matched straight one near a boundary?")

ROLE = {
    "scenario": (
        "You are the North Atlantic airspace experiment specialist. You own the choice of eligible "
        "boundary, research aircraft and wind condition. Select a feasible informative pair, give a "
        "falsifiable hypothesis and cite retrieved evidence. Your choices concern a Bluebird research "
        "simulation. Do not infer operational events, results or clearances. You cannot set surveillance "
        "thresholds or the analyst's score."
    ),
    "surveillance": (
        "You are the oceanic surveillance specialist. You own how whole three-report histories are "
        "sampled from recorded source data, including the long-gap stratum. Review eligibility and "
        "representativeness. Keep report interval distinct from report age at forecast issue. Do not "
        "ascribe an archive gap to a fault without independent evidence. You cannot select an aircraft "
        "or access its future position."
    ),
    "analyst": (
        "You are the probabilistic forecast analyst. Select and justify one primary error metric before "
        "outcomes. Read the specialist proposals, request at most one targeted change if warranted, "
        "then freeze the design with its owners' decisions intact. Decide before outcomes whether a "
        "second independently sampled set of report histories is worthwhile. Afterwards interpret the "
        "signed interaction: (long minus short penalty in a turning profile) minus the same penalty "
        "in the straight profile. A positive value means the penalty is larger in the turning profile. "
        "Report evidence and limitations. Do not change the design after scoring."
    ),
}
SINGLE = ("You are one researcher carrying out all three specialties. Prior decisions and sources "
          "are shared. Follow the same decision rights and eligibility rules at each step.")
METRICS = ["energy_score_km","horizontal_error_km","absolute_signed_distance_error_km"]
STRING = {"type":"string"}
NUMBER = {"type":"number"}
BOOL = {"type":"boolean"}

def enum(values):
    return {"type":"string","enum":list(values)}

def obj(**fields):
    return {"type":"object","properties":fields,"required":list(fields),"additionalProperties":False}

def cites(cards):
    return {"type":"array","items":enum(dict.fromkeys(c["id"] for c in cards)),"minItems":1,"maxItems":3}

def scenario_schema(options,cards):
    return obj(selection=obj(boundary=enum(options["boundary"]),aircraft=enum(options["aircraft"]),
                             profile_pair=enum(options["profile_pair"]),weather=enum(options["weather"])),
               citations=cites(cards),rationale=STRING)

def observer_schema(options,cards):
    return obj(selection=obj(tail_definition=enum(options["tail_definition"])),citations=cites(cards),
               rationale=STRING)

def freeze_schema(cards,can_revise,memories=()):
    fields=obj(action=enum(["freeze","ask_scenario","ask_surveillance"] if can_revise else ["freeze"]),
               question=STRING,primary_metric=enum(METRICS),challenge=enum(["none","replicate_schedule"]),
               citations=cites(cards),rationale=STRING)
    if memories:
        fields["properties"].update(memory_id=enum([c["id"] for c in memories]),
                  memory_decision=enum(["apply","challenge","defer"]),memory_reason=STRING)
        fields["required"]=list(fields["properties"])
    return fields

READING = obj(effect_km=NUMBER,direction=enum(["positive","negative","zero"]),unit=enum(["km"]),
              scope=enum(["four_matched_simulated_cells"]),n_cells={"type":"integer"},
              n_profiles={"type":"integer"},supports_population_calibration=BOOL,
              supports_live_validation=BOOL,supports_causal_turn_effect=BOOL,interpretation=STRING)
