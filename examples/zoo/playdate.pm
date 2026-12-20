// Paper Planets — a PM02 bossa nova, written for the Playdate stereo mixer.
tempo 116
rows 16
instrument paper 10
  step 1 triangle 12 80
  step 3 triangle 0 100
  step 6 triangle 0 68
  step 10 triangle 0 37
  step 18 triangle 0 12
  step 1 triangle 0 0
  release 5
  step 4 triangle 0 4
end
instrument moon 16
  step 4 triangle 0 26
  step 5 triangle 0 70
  step 9 triangle 0 88
  step 9 triangle 0 70
  loop 3
  release 6
  step 5 triangle 0 31
  step 7 triangle 0 5
end
instrument ink 7
  step 1 triangle 12 68
  step 2 triangle 0 94
  step 7 triangle 0 48
  step 14 triangle 0 18
  step 1 triangle 0 0
end
instrument brush 5
  step 1 noise 0 100
  step 2 noise -3 53
  step 4 noise -7 18
  step 1 noise 0 0
end
voice kite @paper 94
voice glow @paper 45
voice chords @ink 59
voice bass @moon 92
voice rim @brush 22
voice rain @brush 21

pattern orbit
kite E5 . G5 . B5 . A5 . G5 . E5 . D5 . - .
glow - . . . E4 . G4 . . . B4 . A4 . . .
chords E4 . B3 . G4 . B3 . A3 . E4 . D4 . A3 .
bass E2 . . . B2 . . . A2 . . . E2 . . .
rim C8 . . . . . C8 . . . . . C8 . . .
rain . . G8?35 . . . . . . . . . G8?25 . . .
end
pattern ribbon
kite C#5 . E5 . G#5 . B5 . A5 . G#5 . E5 . - .
glow . . C#4 . . . E4 . . . G#4 . B4 . . .
chords C#4 . G#3 . E4 . G#3 . A3 . E4 . B3 . E4 .
bass C#2 . . . G#2 . . . A2 . . . E2 . . .
rim C8 . . . . . C8 . . . C8 . . . . .
rain . . . . G8?25 . . . . . . . . . . .
end
pattern telescope
kite F#5 . A5 . C#6 . E6 . C#6 . A5 . F#5 . - .
glow - . . . F#4 . A4 . . . C#5 . E5 . . .
chords F#4 . C#4 . A4 . C#4 . E4 . B3 . F#4 . C#4 .
bass F#2 . . . C#3 . . . E2 . . . B2 . . .
rim C8 . . . . . C8 . . . . . C8 . . .
rain . . G8?32 . . . . . . . G8?23 . . . . .
end
pattern comet
kite B5 . A5 . G#5 . E5 . F#5 . G#5 . B5 . - .
glow . . B4 . . . A4 . . . G#4 . E4 . . .
chords B3 . F#4 . G#4 . D#4 . F#4 . C#4 . B3 . F#4 .
bass B2 . . . F#2 . . . G#2 . . . F#2 . . .
rim C8 . . . C8 . . . . C8 . . . C8 . .
rain . . . . . . . G8?30 . . . . . . . .
end
pattern noon
kite A5 . C#6 . E6 . C#6 . B5 . A5 . G#5 . - .
glow - . . . A4 . C#5 . . . E5 . C#5 . . .
chords A3 . E4 . C#4 . E4 . B3 . F#4 . E4 . B3 .
bass A2 . . . E3 . . . B2 . . . E2 . . .
rim C8 . . . . . C8 . . . C8 . . . . .
rain . G8?30 . . . . . . . . . . . G8?22 .
end
pattern postcard
kite G#5 . B5 . E6 . B5 . A5 . G#5 . E5 . - .
glow . . G#4 . . . B4 . . . E5 . B4 . . .
chords E4 . B3 . G#4 . B3 . A3 . E4 . B3 . E4 .
bass E2 . . . B2 . . . A2 . . . E2 . . .
rim C8 . . C8 . . C8 . . . C8 . . C8 . .
rain . . . G8?28 . . . . . . . . . . . .
end
pattern eclipse
kite D5 . F#5 . A5 . C#6 . A5 . F#5 . E5 . - .
glow - . . . D4 . F#4 . . . A4 . C#5 . . .
chords D4 . A3 . F#4 . A3 . E4 . B3 . D4 . A3 .
bass D2 . . . A2 . . . E2 . . . A2 . . .
rim C8 . . . . . C8 . . . . . C8 . . .
rain . . G8?31 . . . . . . . . . G8?20 . . .
end
pattern landing
kite E5 . G#5 . B5 . E6 . B5 . G#5 . E5 . - .
glow . . E4 . . . G#4 . . . B4 . E5 . . .
chords E4 . B3 . G#4 . B3 . C#4 . G#3 . A3 . B3 .
bass E2 . . . B2 . . . C#3 . . . A2 . B2 .
rim C8 . . . C8 . . . C8 . . . C8 . . .
rain G8?25 . . . . . . . . . . . . . . .
end
pattern reprise
kite - . B4 E5 . G5 . . F#5 E5 . D5 . . B4 .
glow E4 . G4 . . . B4 . A4 . . . F#4 . . .
chords E4 . - B3 . . D4 . - C4 . . A3 . E4 -
bass E2 . . . B2 . . A2 . . . . E2 . . -
rim C8 . . C8 . . . C8 . . C8 . . . C8 .
rain - . . . . . . . . . . . . . . .
end
pattern tails
kite C#5 . E5 . . G#5 . B5 . . C#6 . A5 . G#5 .
glow . . . . E4 . . C#4 . . . . A4 . G#4 .
chords C#4 . G#3 . . . E4 . . F#4 . . C#4 . . -
bass C#3 . . . G#2 . . . F#2 . . . C#3 . . .
rim . . . C8 . . C8 . . . . C8 . . C8 .
rain . . G8?25 . . . . . . . . . . G8?35 . .
end
pattern coda
kite B5 . . G#5 . . E5 F#5 . . B4 . E5 . . -
glow E5 . . . B4 . G#4 . . F#4 . . E4 . . -
chords G#4 . F#4 . . E4 . . D4 . G#3 . B3 . . -
bass E2 . . . B2 . . . E3 . . . E2 . . -
rim C8 . . . . . C8 . . C8 . . C8 . . -
rain . . . . . . . . . . . . . . . -
end
play orbit ribbon telescope comet noon postcard eclipse landing reprise tails telescope comet noon postcard eclipse coda
sfx stamp @paper 72 4 70
E5 B5 E6 B6 E7 -
end
