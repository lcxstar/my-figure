import json
import sys
import tempfile
import unittest
from pathlib import Path
from PIL import Image, ImageDraw
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import cover_photo
import cover_qa

class CoverColorV40(unittest.TestCase):
    def test_grade_and_gate(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            src=root/"source.png"
            im=Image.new("RGB",(500,700),(60,65,70))
            d=ImageDraw.Draw(im)
            d.ellipse((30,140,470,560),fill=(205,193,170))
            d.ellipse((110,210,390,490),fill=(145,105,55))
            im.save(src)
            cfg={"file":"source.png","output":"cover.png","canvas":[600,800],
                 "mask":{"mode":"ellipse","center":[.5,.5],"radius":[.44,.3],"feather_px":0},
                 "subject_width_fraction":.92,
                 "color":{"brightness":1.04,"contrast":1.03,"saturation":1.13,"sharpness":1.05,"shadow_lift":.05}}
            cp=root/"config.json"
            cp.write_text(json.dumps(cfg))
            out,meta=cover_photo.render(cp)
            mask=root/"cover_final_mask.png"
            proof=root/"cover_QA.json"
            review=root/"review.json"
            data=cover_qa.review_template(cover_qa.sha256(out),cover_qa.sha256(src))
            data["checks"]={k:True for k in cover_qa.VISUAL_CHECKS}
            data["observations"]={k:"synthetic gate fixture only" for k in cover_qa.VISUAL_CHECKS}
            review.write_text(json.dumps(data))
            result=cover_qa.inspect(out,src,mask,review,proof)
            self.assertEqual(result["status"],"pass_manual_checked",result)
            self.assertGreater(result["color_correction_metrics"]["mean_abs_rgb_delta"],2)
            self.assertEqual(cover_qa.inspect(out,src,mask,review)["status"],"review_required")
            data["observations"]["thumbnail_appealing"]=""
            review.write_text(json.dumps(data))
            self.assertEqual(cover_qa.inspect(out,src,mask,review,proof)["status"],"review_required")
            (root/"cover_graded_source.png").write_bytes(b"tamper")
            self.assertEqual(cover_qa.inspect(out,src,mask,review,proof)["status"],"fail")
    def test_neutral_grade_still_requires_review(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            src=root/"source.png"
            Image.new("RGB",(500,700),(150,150,150)).save(src)
            cp=root/"config.json"
            cp.write_text(json.dumps({"file":"source.png","output":"cover.png","canvas":[600,800],
              "mask":{"mode":"ellipse","center":[.5,.5],"radius":[.4,.3]},
              "subject_width_fraction":.92,"white_balance":"none",
              "color":{"brightness":1,"contrast":1,"saturation":1,"sharpness":1,"shadow_lift":0}}))
            out,_=cover_photo.render(cp)
            result=cover_qa.inspect(out,src,root/"cover_final_mask.png",grade_report=root/"cover_QA.json")
            self.assertIn("COLOR_CORRECTION_LOW_EFFECT_ADVISORY",result["warnings"])
            self.assertEqual(result["status"],"review_required")

if __name__=="__main__":
    unittest.main()
