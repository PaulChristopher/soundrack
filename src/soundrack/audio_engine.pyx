#
# Based on https://github.com/josephernest/SamplerBox/blob/master/samplerbox_audio.pyx
#
"""Cython based audio mixer engine which does all the heavy work of preparing the audio output

"""
import cython
import numpy
cimport numpy


def mixaudiobuffers(list playingsounds, list rmlist, int frame_count, numpy.ndarray FADEOUT, int FADEOUTLENGTH, numpy.ndarray SPEED):
    cdef int i, ii, k, l, N, length, looppos, fadeoutpos
    cdef float attenuation
    cdef double speed, pos, j       # float is not precise enough for positions in long samples
    cdef numpy.ndarray b = numpy.zeros(2 * frame_count, numpy.float32)      # output buffer
    cdef float* bb = <float *> (b.data)                                     # and its pointer
    cdef numpy.ndarray z
    cdef short* zz
    cdef float* fadeout = <float *> (FADEOUT.data)

    for snd in playingsounds:
        pos = snd.pos
        fadeoutpos = snd.fadeoutpos
        looppos = snd.loop
        length = snd.nframes
        snd.tuning += snd.bend_increment
        speed = SPEED[snd.note - snd.sound.midinote] + snd.tuning
        z = snd.sound.data
        zz = <short *> (z.data)

        # Never access memory outside of the sample: The loops below read frame k and k + 1 with 0 <= k <= length - 2
        length = min(length, z.shape[0] // 2)
        if looppos < 0 or looppos + 1 > length - 2:
            looppos = -1
        if pos < 0:
            pos = snd.pos = 0
        if speed <= 0:
            speed = 0                   # Stand still, but do not play backwards
            if snd.bend_increment < 0:  # Slowed down to a standstill: Sound has ended
                rmlist.append(snd)
                continue

        attenuation = snd.localvolume

        N = frame_count

        if (pos + frame_count * speed > length - 4) and (looppos == -1):
            rmlist.append(snd)
            N = <int> ((length - 4 - pos) / speed) if speed > 0 else 0

        if snd.isfadeout:
            if fadeoutpos > FADEOUTLENGTH:
                rmlist.append(snd)
            ii = 0
            for i in range(N):
                j = pos + ii * speed
                ii += 1
                k = <int> j
                if k > length - 2:
                    pos = looppos + 1
                    snd.pos = pos
                    ii = 0
                    j = pos + ii * speed
                    k = <int> j
                bb[2 * i] += (zz[2 * k] + (j - k) * (zz[2 * k + 2] - zz[2 * k])) * attenuation * fadeout[fadeoutpos + i]                   # linear interpolation
                bb[2 * i + 1] += (zz[2 * k + 1] + (j - k) * (zz[2 * k + 3] - zz[2 * k + 1])) * attenuation * fadeout[fadeoutpos + i]
            snd.fadeoutpos += i

        else:
            ii = 0
            for i in range(N):
                j = pos + ii * speed
                ii += 1
                k = <int> j
                if k > length - 2:
                    pos = looppos + 1
                    snd.pos = pos
                    ii = 0
                    j = pos + ii * speed
                    k = <int> j
                bb[2 * i] += (zz[2 * k] + (j - k) * (zz[2 * k + 2] - zz[2 * k])) * attenuation                                            # linear interpolation
                bb[2 * i + 1] += (zz[2 * k + 1] + (j - k) * (zz[2 * k + 3] - zz[2 * k + 1])) * attenuation

        snd.pos += ii * speed

    return b

def binary24_to_int16(char *data, int length):
    cdef int i
    res = numpy.zeros(length, numpy.int16)
    b = <char *>((<numpy.ndarray>res).data)
    for i in range(length):
        b[2*i] = data[3*i+1]
        b[2*i+1] = data[3*i+2]
    return res
    