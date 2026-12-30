"""Makes a folder that looks like Sovol's files, for the tests. Sovol's own files are not
in this package. The macros here do nothing: they have the right names, and the lines
that our patch expects stand at the right places. Everything else is a comment."""
import json, os, sys
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)
import m1d

SETTINGS = {
    'printer.cfg': """[include extruder.cfg]
[include flexible_extruder.cfg]
[include nozzle_heater.cfg]
[include auxiliary_feed.cfg]
[include mainsail.cfg]
[include Macro.cfg]
[include nozzle_changer.cfg]
[include user_config.cfg]

[printer]
kinematics: none
max_velocity: 100
max_accel: 1000

[homing_override]
gcode:
    M400

[heater_bed]
max_temp: 100

[idle_timeout]
timeout: 1800

[input_shaper]

#*# <---------------------- SAVE_CONFIG ---------------------->
#*# DO NOT EDIT THIS BLOCK OR BELOW. The contents are auto-generated.
#*#
#*# [input_shaper]
#*# shaper_type_x = mzv
#*# shaper_freq_x = 40.0
#*#
#*# [tool T1]
#*# gcode_z_offset = 0.1
#*#
""",
    'extruder.cfg': "[extruder]\nmax_temp: 300\n\n[heater_fan extruder_fan]\nfan_speed: 1.0\n",
    'flexible_extruder.cfg': "[extruder_stepper flexible]\nextruder: extruder\n",
    'nozzle_heater.cfg': "".join("[heater_generic Nozzle_%d]\nmax_temp: 300\n\n" % n for n in range(1, 7)),
    'auxiliary_feed.cfg': "[auxiliary_feed]\nspeed: 100\n",
    'nozzle_changer.cfg': "[nozzle_changer]\nspeed: 100\n\n",
    'saved_variables.cfg': "[Variables]\ncontinue_printing_nozzle_enabled = False\n"
                           "map_nozzles = '0123456'\nwas_interrupted = False\n",
    'shell_command.cfg': '', 'timelapse.cfg': '', 'user_config.cfg': '[user_config]\n',
    'chamber_hot.cfg': ''}

def macro_file(patch):
    """Macro.cfg: the sections that the patch changes, with the lines that it looks for"""
    sections = {}
    for name, at, _, old, _ in m1d.read_patch(patch):
        lines = sections.setdefault(name, ['[%s]\n' % name])
        if at and len(lines) == 1:
            lines.append('gcode:\n')
        lines += ['    # line %d\n' % n for n in range(len(lines), at)]
        lines[at:at + len(old)] = old
    return sections

def make(folder):
    os.makedirs(folder + '/config'); os.makedirs(folder + '/klippy')
    with open(REPO + '/patches/Macro.cfg.patch') as f:
        sections = macro_file(f.read())
    known = json.load(open(REPO + '/sovol-versions/firmware-186.json'))['macros']
    have = {m1d.macro_key(n) for n in sections} | {'homing_override', 'gcode_macro _global_var'}
    rest = ['[%s]\ngcode:\n    M400\n\n' % (n.split()[0] + ' ' + n.split()[1].upper())
            for n in sorted(known) if n not in have]
    files = dict(SETTINGS)
    files['Macro.cfg'] = ('[gcode_macro _global_var]\nvariable_pause_resume_travel_speed: 150\ngcode:\n\n'
                          + ''.join(''.join(l) + '\n' for l in sections.values()))
    files['nozzle_changer.cfg'] += ''.join(rest)
    for name, text in files.items():
        with open(folder + '/config/' + name, 'w') as f:
            f.write(text)
    return folder

def fingerprints(config):
    """The fingerprints of the macros in a config folder, for the list of known versions"""
    out = {}
    for name in m1d.SOVOL_FILES:
        for section, lines in m1d.split(m1d.read(config + name)):
            key = m1d.macro_key(section)
            if key:
                out[key] = m1d.fingerprint(lines)
    return out
