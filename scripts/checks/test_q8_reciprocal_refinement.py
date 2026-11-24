"""CPU exact-rational F32 FMA oracle; no native, GPU or model initialization."""
from fractions import Fraction
import math
from pathlib import Path
import struct
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'runtime'))
from patches.q8_reciprocal_refinement import patch_shader
from audit_rotation_capture import f32,rotated


def rounded_F32(value):
    sign=int(value<0);value=abs(value)
    if not value:return 0.0
    n,d=value.numerator,value.denominator;e=n.bit_length()-d.bit_length()
    if (e>=0 and n<d<<e) or (e<0 and n<<(-e)<d):e-=1
    shift=149 if e<-126 else 23-e
    if shift>=0:n<<=shift
    else:d<<=-shift
    q,r=divmod(n,d)
    if 2*r>d or (2*r==d and q%2):q+=1
    if e<-126:bits=q
    else:
        if q==1<<24:q>>=1;e+=1
        bits=0x7f800000 if e>127 else ((e+127)<<23)|(q-(1<<23))
    return struct.unpack('<f',struct.pack('<I',(sign<<31)|bits))[0]


def fma_F32(a,b,c):return rounded_F32(Fraction(a)*Fraction(b)+Fraction(c))


def refined(d,approx):
    if d<=0 or not math.isfinite(d) or not math.isfinite(approx):return approx
    return fma_F32(approx,fma_F32(-d,approx,1.0),approx)


class ReciprocalRefinementTests(unittest.TestCase):
    def test_exact_rational_FMA_oracle_handles_ties_subnormals_and_cancellation(self):
        unit=Fraction(1,1<<23)
        self.assertEqual(rounded_F32(1+unit/2),1.0)
        self.assertEqual(rounded_F32(1+3*unit/2),1+2*unit)
        self.assertEqual(rounded_F32(Fraction(1,1<<150)),0.0)
        self.assertEqual(rounded_F32(Fraction(3,1<<150)),2**-148)
        self.assertEqual(rounded_F32(-1-unit/2),-1.0)
        self.assertEqual(fma_F32(1+2**-23,1-2**-23,-1.0),-2**-46)

    def test_observed_one_ULP_reciprocal_error_is_corrected_without_widening(self):
        d=f32(2.96484375/127);exact=f32(1/d);observed=42.83531188964844
        self.assertEqual(refined(d,observed),exact)
        self.assertEqual(f32(1.482421875*observed),63.500003814697266)
        self.assertEqual(f32(1.482421875*refined(d,observed)),63.499996185302734)

    def test_bounded_rotated_cache_scales_correct_adjacent_reciprocal_values(self):
        scales=set()
        for which in (0,1):
            for row in range(17):
                data=rotated(which,row)
                for at in range(0,len(data),32):scales.add(f32(max(map(abs,data[at:at+32]))/127))
        checks=0
        for d in scales:
            if not d:continue
            expected=f32(1/d);bits=struct.unpack('<I',struct.pack('<f',expected))[0]
            for delta in (-1,0,1):
                approx=struct.unpack('<f',struct.pack('<I',bits+delta))[0]
                self.assertEqual(refined(d,approx),expected);checks+=1
        self.assertGreater(checks,50)

    def test_zero_and_nonfinite_fallback_does_not_form_infinity_times_zero(self):
        self.assertEqual(refined(0.0,0.0),0.0)
        self.assertEqual(refined(float('inf'),0.0),0.0)
        self.assertEqual(refined(2**-149,float('inf')),float('inf'))

    def test_only_Q8_reciprocal_is_refined_in_F32_and_original_store_stays(self):
        original='    const float id = (d != 0.0) ? 1.0/d : 0.0;'
        text=original+'\n#if defined(DATA_A_Q8_0)\n'+original+'\nint8_t(round(x0));\n#if defined(DATA_A_Q1_0)\n'+original
        result=patch_shader(text)
        self.assertEqual(result.count(original),2);self.assertIn('precise float residual',result)
        self.assertIn('fma(id_approx, residual, id_approx)',result);self.assertIn('int8_t(round(x0));',result)
        self.assertNotIn('double',result)
        with self.assertRaises(ValueError):patch_shader(result)
