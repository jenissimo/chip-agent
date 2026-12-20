// Glass Harbour — F major, a music box with a distant answering voice.
tempo 96
rows 16

instrument glass 10
  step 1 triangle 12 80
  step 3 triangle 0 100
  step 4 triangle 0 75
  step 6 triangle 0 53
  step 9 triangle 0 32
  step 14 triangle 0 17
  step 22 triangle 0 8
  step 1 triangle 0 0
  release 9
  step 3 triangle 0 6
end

instrument tide 15
  step 4 triangle 0 32
  step 5 triangle 0 70
  step 8 triangle 0 90
  step 8 triangle 0 82
  loop 3
  release 5
  step 4 triangle 0 45
  step 5 triangle 0 18
  step 6 triangle 0 6
end

instrument wood 8
  step 2 triangle 12 62
  step 4 triangle 0 95
  step 10 triangle 0 60
  step 12 triangle 0 35
  step 20 triangle 0 18
  step 1 triangle 0 0
end

instrument brush 5
  step 1 noise 0 100
  step 2 noise -4 57
  step 4 noise -8 24
  step 5 noise -9 9
  step 1 noise 0 0
end

voice melody @glass 95
voice bass @tide 94
voice pluck @wood 62
voice echo @glass 32
voice beat @brush 17

pattern harbour
  melody A4 . C5 . . . F5 . G5 . . . A5 . . .
  bass F2 . . . . . - . C3 . . . . . - .
  pluck F3 . . A3 . C4 . . E4 . . C4 . A3 . .
  echo - . . . A4 . C5 . . . F5 . G5 . . .
  beat - . . . G8 . . . . . G8?35 . C8 . . .
end
pattern lantern
  melody G5 . . . E5 . D5 . C5 . . . . . . .
  bass E2 . . . . . - . G2 . . . . . - .
  pluck G3 . . C4 . E4 . . G4 . . E4 . C4 . .
  echo . . A5 . G5 . . . E5 . D5 . C5 . . .
  beat C8 . . . G8 . . . . . . . C8 . G8?60 .
end
pattern horizon
  melody F5 . . A5 . . C6 . A5 . . . G5 . F5 .
  bass D2 . . . . . - . A2 . . . . . - .
  pluck F3 . . A3 . C4 . . D4 . . C4 . A3 . .
  echo A4 . . . F5 . . A5 . . C6 . A5 . . .
  beat - . . . G8 . . . C8?60 . . . G8 . . .
end
pattern shore
  melody D5 . . . F5 . D5 . C5 . . . . . G4?50 .
  bass Bb2 . . . . . - . C3 . . . . . - .
  pluck F3 . . Bb3 . D4 . . E4 . . G3 . C4 . .
  echo G5 . F5 . D5 . . . F5 . D5 . C5 . . .
  beat C8 . . . G8 . . . C8 . . . - . . .
end
play harbour lantern horizon shore

sfx pearl @glass 47 4 100
G5 C6 E6 . .
end
