// PROTOTYPE - NOT FOR PRODUCTION
// Question: Is raising corruption a tempting and dangerous choice every time?
// Date: 2026-12-01
// Every tuning value lives here, each with value, min, max and step. The game reads them live
// through tune.<name> (index.html); the tweak panel, an add-on, writes them back here.
window.CONFIG = {
  seed: 1, // every gameplay random call reads rng(), seeded from this (or ?seed= in the address)
  volume: { value: 0.5, min: 0, max: 1, step: 0.05 },

  // ---- Farm (seconds, bone coins) -----------------------------------------------------
  grow_time: { value: 4, min: 1, max: 30, step: 0.5 },          // seconds from sowing to ripe
  crop_value: { value: 4, min: 1, max: 50, step: 1 },           // coins per harvest
  plot_cost: { value: 20, min: 5, max: 500, step: 5 },          // first extra plot
  plot_cost_growth: { value: 1.55, min: 1.05, max: 3, step: 0.05 },

  // ---- Thralls and the empire ---------------------------------------------------------
  thrall_cost: { value: 12, min: 1, max: 200, step: 1 },
  thrall_growth: { value: 1.22, min: 1.01, max: 2, step: 0.01 },
  thrall_rate: { value: 0.3, min: 0, max: 10, step: 0.1 },      // coins per second each
  thrall_work: { value: 1.2, min: 0.2, max: 5, step: 0.1 },     // seconds to sow or reap one plot
  thrall_speed: { value: 45, min: 10, max: 120, step: 5 },      // walk, pixels per second
  mill_cost: { value: 100, min: 10, max: 2000, step: 10 },
  mill_growth: { value: 1.2, min: 1.01, max: 2, step: 0.01 },
  mill_rate: { value: 3, min: 0.5, max: 50, step: 0.5 },
  well_cost: { value: 900, min: 100, max: 20000, step: 100 },
  well_growth: { value: 1.22, min: 1.01, max: 2, step: 0.01 },
  well_rate: { value: 18, min: 1, max: 300, step: 1 },
  milestone_every: { value: 5, min: 2, max: 25, step: 1 },      // owned per milestone
  milestone_mult: { value: 2, min: 1.1, max: 5, step: 0.1 },    // output multiplier per milestone

  // ---- Corruption (levels 0 to 5) -----------------------------------------------------
  corr_speed: { value: 0.3, min: 0, max: 1, step: 0.05 },       // crop speed added per level
  corr_yield: { value: 0.22, min: 0, max: 1, step: 0.01 },      // coin yield added per level
  corr_rot_chance: { value: 0.05, min: 0, max: 0.3, step: 0.01 },  // rotbloom per harvest per level
  corr_well: { value: 0.12, min: 0, max: 1, step: 0.01 },       // soul well output per level
  corr_loot: { value: 0.15, min: 0, max: 1, step: 0.05 },       // dungeon drops added per level
  blight_int_2: { value: 40, min: 5, max: 120, step: 1 },       // seconds between blights at level 2
  blight_int_3: { value: 22, min: 5, max: 120, step: 1 },
  blight_int_4: { value: 14, min: 3, max: 120, step: 1 },
  blight_int_5: { value: 8, min: 2, max: 120, step: 1 },
  blight_warning: { value: 4, min: 1, max: 10, step: 0.5 },     // seconds to tap a warned plot
  blight_taps: { value: 3, min: 1, max: 8, step: 1 },           // taps to cleanse a blighted plot
  raid_int_2: { value: 60, min: 10, max: 200, step: 5 },
  raid_int_3: { value: 30, min: 5, max: 200, step: 1 },
  raid_int_4: { value: 20, min: 5, max: 200, step: 1 },
  raid_int_5: { value: 12, min: 3, max: 200, step: 1 },
  raid_speed: { value: 15, min: 5, max: 60, step: 1 },          // pixels per second
  raid_taps: { value: 3, min: 1, max: 8, step: 1 },
  raid_steal: { value: 0.05, min: 0, max: 0.5, step: 0.01 },    // share of coins lost when one feeds

  // ---- Hero -----------------------------------------------------------------------------
  hero_hp: { value: 40, min: 10, max: 300, step: 5 },
  hero_atk: { value: 5, min: 1, max: 50, step: 1 },
  hero_interval: { value: 1, min: 0.2, max: 3, step: 0.05 },    // seconds per swing
  hero_kill_heal: { value: 3, min: 0, max: 50, step: 1 },
  flee_time: { value: 1.5, min: 0, max: 5, step: 0.1 },         // seconds to escape mid-fight
  rest_time: { value: 5, min: 0, max: 30, step: 0.5 },          // rest after a full defeat

  // ---- Foes (floors 1-4 use base numbers; 5-7 multiply them) ---------------------------
  hound_hp: { value: 20, min: 5, max: 200, step: 1 },
  hound_dmg: { value: 2, min: 1, max: 30, step: 0.5 },          // per bite, two bites
  hound_interval: { value: 2, min: 0.5, max: 6, step: 0.1 },
  wight_hp: { value: 34, min: 5, max: 300, step: 1 },
  wight_dmg: { value: 9, min: 1, max: 60, step: 1 },
  wight_interval: { value: 2.8, min: 0.5, max: 8, step: 0.1 },
  spitter_hp: { value: 30, min: 5, max: 300, step: 1 },
  spitter_dmg: { value: 2, min: 0, max: 30, step: 0.5 },
  spitter_poison: { value: 2, min: 0, max: 20, step: 0.5 },     // damage per second, ignores armour
  spitter_poison_time: { value: 3, min: 0, max: 10, step: 0.5 },
  spitter_interval: { value: 2.5, min: 0.5, max: 8, step: 0.1 },
  knight_hp: { value: 80, min: 20, max: 600, step: 5 },
  knight_dmg: { value: 6, min: 1, max: 60, step: 1 },
  knight_cleave: { value: 3, min: 1, max: 6, step: 0.5 },       // third swing multiplier
  knight_interval: { value: 1.8, min: 0.5, max: 6, step: 0.1 },
  lord_hp: { value: 360, min: 50, max: 2000, step: 10 },
  lord_dmg: { value: 13, min: 1, max: 100, step: 1 },
  lord_burst: { value: 28, min: 1, max: 150, step: 1 },         // every fourth attack
  lord_drain: { value: 0.5, min: 0, max: 2, step: 0.1 },        // heals this share of damage dealt
  lord_interval: { value: 2, min: 0.5, max: 6, step: 0.1 },
  deep_hp_5: { value: 2.4, min: 1, max: 8, step: 0.1 },
  deep_hp_6: { value: 2.8, min: 1, max: 8, step: 0.1 },
  deep_hp_7: { value: 3, min: 1, max: 8, step: 0.1 },
  deep_dmg_5: { value: 1.7, min: 1, max: 5, step: 0.1 },
  deep_dmg_6: { value: 1.8, min: 1, max: 5, step: 0.1 },
  deep_dmg_7: { value: 1.9, min: 1, max: 5, step: 0.1 },
  loot_coin: { value: 12, min: 1, max: 200, step: 1 },          // coins per floor depth
  loot_iron: { value: 2, min: 1, max: 20, step: 1 },            // iron on floor 1
  ember_bonus: { value: 0.12, min: 0, max: 1, step: 0.02 },     // extra ember chance per corruption level

  // ---- Forge: three tiers each. atk, hp, armour and heal replace the tier before -------
  blade1_atk: { value: 2, min: 1, max: 50, step: 1 }, blade1_iron: { value: 3, min: 0, max: 99, step: 1 }, blade1_ember: { value: 0, min: 0, max: 99, step: 1 }, blade1_rot: { value: 1, min: 0, max: 99, step: 1 }, blade1_coin: { value: 0, min: 0, max: 99999, step: 10 },
  blade2_atk: { value: 5, min: 1, max: 50, step: 1 }, blade2_iron: { value: 9, min: 0, max: 99, step: 1 }, blade2_ember: { value: 0, min: 0, max: 99, step: 1 }, blade2_rot: { value: 3, min: 0, max: 99, step: 1 }, blade2_coin: { value: 250, min: 0, max: 99999, step: 10 },
  blade3_atk: { value: 10, min: 1, max: 50, step: 1 }, blade3_iron: { value: 16, min: 0, max: 99, step: 1 }, blade3_ember: { value: 4, min: 0, max: 99, step: 1 }, blade3_rot: { value: 6, min: 0, max: 99, step: 1 }, blade3_coin: { value: 1500, min: 0, max: 99999, step: 50 },
  mail1_hp: { value: 20, min: 0, max: 500, step: 5 }, mail1_arm: { value: 1, min: 0, max: 20, step: 1 }, mail1_iron: { value: 5, min: 0, max: 99, step: 1 }, mail1_ember: { value: 0, min: 0, max: 99, step: 1 }, mail1_rot: { value: 0, min: 0, max: 99, step: 1 }, mail1_coin: { value: 40, min: 0, max: 99999, step: 10 },
  mail2_hp: { value: 50, min: 0, max: 500, step: 5 }, mail2_arm: { value: 2, min: 0, max: 20, step: 1 }, mail2_iron: { value: 12, min: 0, max: 99, step: 1 }, mail2_ember: { value: 0, min: 0, max: 99, step: 1 }, mail2_rot: { value: 2, min: 0, max: 99, step: 1 }, mail2_coin: { value: 300, min: 0, max: 99999, step: 10 },
  mail3_hp: { value: 100, min: 0, max: 500, step: 5 }, mail3_arm: { value: 4, min: 0, max: 20, step: 1 }, mail3_iron: { value: 18, min: 0, max: 99, step: 1 }, mail3_ember: { value: 4, min: 0, max: 99, step: 1 }, mail3_rot: { value: 4, min: 0, max: 99, step: 1 }, mail3_coin: { value: 1800, min: 0, max: 99999, step: 50 },
  charm1_heal: { value: 8, min: 0, max: 100, step: 1 }, charm1_haste: { value: 0, min: 0, max: 0.6, step: 0.05 }, charm1_iron: { value: 3, min: 0, max: 99, step: 1 }, charm1_ember: { value: 0, min: 0, max: 99, step: 1 }, charm1_rot: { value: 2, min: 0, max: 99, step: 1 }, charm1_coin: { value: 80, min: 0, max: 99999, step: 10 },
  charm2_heal: { value: 14, min: 0, max: 100, step: 1 }, charm2_haste: { value: 0.15, min: 0, max: 0.6, step: 0.05 }, charm2_iron: { value: 8, min: 0, max: 99, step: 1 }, charm2_ember: { value: 0, min: 0, max: 99, step: 1 }, charm2_rot: { value: 5, min: 0, max: 99, step: 1 }, charm2_coin: { value: 400, min: 0, max: 99999, step: 10 },
  charm3_heal: { value: 25, min: 0, max: 100, step: 1 }, charm3_haste: { value: 0.3, min: 0, max: 0.6, step: 0.05 }, charm3_iron: { value: 12, min: 0, max: 99, step: 1 }, charm3_ember: { value: 5, min: 0, max: 99, step: 1 }, charm3_rot: { value: 8, min: 0, max: 99, step: 1 }, charm3_coin: { value: 2000, min: 0, max: 99999, step: 50 },

  // ---- Rewards, raids and fight timing -------------------------------------------------
  bloom_mult: { value: 3, min: 1, max: 20, step: 0.5 }, // a rotbloom harvest pays this many crops
  purge_reward: { value: 1, min: 0, max: 10, step: 0.5 }, // crops paid for tapping a warned plot in time
  raid_bounty: { value: 3, min: 0, max: 30, step: 1 }, // crops paid for killing a gnawer
  raid_rot_chance: { value: 0.25, min: 0, max: 1, step: 0.05 }, // chance a killed gnawer drops a rotbloom
  raid_max: { value: 4, min: 1, max: 12, step: 1 }, // gnawers on the field at once
  grace_stirring: { value: 15, min: 0, max: 60, step: 1 }, // least seconds before blight after raising to level 2
  grace_hungry: { value: 8, min: 0, max: 60, step: 1 }, // least seconds before blight after raising to 3 or more
  grace_raid_extra: { value: 3, min: 0, max: 30, step: 1 }, // seconds a raid waits beyond that
  first_blight: { value: 20, min: 1, max: 120, step: 1 }, // blight timer on a new farm
  first_raid: { value: 25, min: 1, max: 120, step: 1 }, // raid timer on a new farm
  retreat_rest: { value: 0.6, min: 0, max: 1, step: 0.05 }, // share of the rest time after a retreat
  lord_loot: { value: 8, min: 1, max: 50, step: 1 }, // Grave Lord coin multiplier
  elite_ember: { value: 1, min: 0, max: 10, step: 1 }, // extra embers for the first Gallows Knight
  enter_time: { value: 0.8, min: 0, max: 3, step: 0.1 }, // seconds a foe takes to step in
  hero_first_swing: { value: 0.4, min: 0, max: 3, step: 0.1 }, // seconds before the first swing
  foe_first_attack: { value: 1.2, min: 0, max: 5, step: 0.1 }, // seconds before a foe first attacks
  hound_bite_gap: { value: 0.2, min: 0.05, max: 1, step: 0.05 }, // seconds between the two bites
  knight_every: { value: 3, min: 2, max: 8, step: 1 }, // every this many swings is a cleave
  lord_every: { value: 4, min: 2, max: 8, step: 1 }, // every this many attacks is a grave burst
  risky_hp: { value: 0.3, min: 0, max: 1, step: 0.05 }, // a forecast ending under this share of health reads RISKY

  // ---- Sacrifice and time away ---------------------------------------------------------
  soul_divisor: { value: 800, min: 50, max: 20000, step: 50 },  // souls = sqrt(earned / this)
  soul_bonus: { value: 0.25, min: 0.05, max: 2, step: 0.05 },   // multiplier added per soul
  away_rate: { value: 0.5, min: 0, max: 1, step: 0.05 },        // share of the live rate earned while away
  away_cap_hours: { value: 8, min: 1, max: 72, step: 1 },
  away_min: { value: 30, min: 5, max: 600, step: 5 },           // seconds away before a welcome-back
  away_rot: { value: 0.15, min: 0, max: 0.33, step: 0.01 },     // away earnings lost per level above 2
};
