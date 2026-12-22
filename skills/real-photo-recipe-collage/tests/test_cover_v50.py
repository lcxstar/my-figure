"""V5.0 adaptive cover regressions (synthetic only)."""
import json
import sys
import tempfile
import unittest
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import cover_photo
import cover_qa

class AdaptiveCover(unittest.TestCase):
    def test_dark_and_bright_receive_different_corrections(self):
        mask=Image.new("L",(180,180),255)
        dark=Image.new("RGB",(180,180),(65,50,40))
        bright=Image.new("RGB",(180,180),(244,244,244))
        d,_,dp=cover_photo.grade_adaptive(dark,mask,"none")
        b,_,bp=cover_photo.grade_adaptive(bright,mask,"none")
        self.assertGreater(dp["shadow_lift"],bp["shadow_lift"])
        self.assertGreater(dp["midtone_lift"],bp["midtone_lift"])
        self.assertGreater(np.asarray(d).mean(),np.asarray(dark).mean())
        np.testing.assert_array_equal(np.asarray(b),np.asarray(bright))

    def test_saturated_highlights_preserved(self):
        a=np.zeros((180,180,3),np.uint8)
        a[:90]=(250,250,250)
        a[90:]=(245,30,20)
        orig=Image.fromarray(a)
        mask=Image.new("L",orig.size,255)
        out,_,params=cover_photo.grade_adaptive(orig,mask,"none")
        b=np.asarray(out)
        self.assertLessEqual(params["saturation_gain"],.1)
        self.assertLessEqual((b.max(axis=2)>=254).mean(),.06)
        self.assertTrue(np.all(b[90:,:,0]>b[90:,:,1]))

    def test_default_adaptive_and_reviewed_low_effect(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            src=root/"source.png"
            Image.new("RGB",(400,500),(244,244,244)).save(src)
            cp=root/"config.json"
            cp.write_text(json.dumps({"file":"source.png","output":"cover.png","canvas":[600,800],
                "mask":{"mode":"ellipse","center":[.5,.5],"radius":[.4,.3]},
                "white_balance":"none","contact_shadow":0}))
            out,meta=cover_photo.render(cp)
            self.assertEqual(meta["color_mode"],"adaptive")
            proof=root/"cover_QA.json"
            mask=root/"cover_final_mask.png"
            qa=cover_qa.inspect(out,src,mask,grade_report=proof)
            self.assertIn("COLOR_CORRECTION_LOW_EFFECT_ADVISORY",qa["warnings"])
            self.assertEqual(qa["status"],"review_required")
            review=cover_qa.review_template(cover_qa.sha256(out),cover_qa.sha256(src))
            review["checks"]={k:True for k in cover_qa.VISUAL_CHECKS}
            review["observations"]={k:"synthetic gate fixture only" for k in cover_qa.VISUAL_CHECKS}
            rp=root/"review.json"
            rp.write_text(json.dumps(review))
            self.assertEqual(cover_qa.inspect(out,src,mask,rp,proof)["status"],"pass_manual_checked")

    def test_shadow_direction_changes_and_does_not_change_background_corner(self):
        bg=Image.new("RGB",(400,500),(220,220,220))
        a=Image.new("L",(180,140),0)
        ImageDraw.Draw(a).ellipse((0,0,179,139),fill=255)
        right=cover_photo.add_layered_shadow(bg,a,(110,180),.18,(.03,.02))
        left=cover_photo.add_layered_shadow(bg,a,(110,180),.18,(-.03,.02))
        self.assertNotEqual(right.tobytes(),left.tobytes())
        self.assertEqual(right.getpixel((0,0)),bg.getpixel((0,0)))

if __name__=="__main__":unittest.main()
