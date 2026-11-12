"""Encode the frozen observed frame sequences using the Haneda feature encoder."""
import argparse
import json
from pathlib import Path

import numpy as np

from shared_visual_memory import digest


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--root', type=Path, required=True)
    parser.add_argument('--data', type=Path, required=True)
    args = parser.parse_args()
    manifest = args.data / 'recordings.json'
    protocol = json.loads((args.data / 'protocol.json').read_text())
    assert digest(manifest) == protocol['recordings_sha256']
    import torch
    from PIL import Image
    from torchvision.models import resnet18, ResNet18_Weights
    from torchvision.transforms import Compose, Normalize, Resize, ToTensor
    encoder = resnet18(weights=ResNet18_Weights.IMAGENET1K_V1)
    encoder.fc = torch.nn.Identity()
    encoder = encoder.cuda().eval()
    transform = Compose([Resize((224, 224)), ToTensor(),
                         Normalize([.485, .456, .406], [.229, .224, .225])])
    features = {}
    with torch.inference_mode():
        for clip in json.loads(manifest.read_text()):
            images = []
            for frame in clip['frames']:
                path = args.root / frame['file']
                if digest(path) != frame['sha256']:
                    raise ValueError('Changed source image')
                with Image.open(path) as im:
                    images.append(transform(im.convert('RGB')))
            features[clip['recording']] = torch.nn.functional.normalize(encoder(torch.stack(images).cuda()), dim=1).cpu().numpy()
    target = args.data / 'features.npz'
    np.savez(target, **features)
    receipt = dict(recordings_sha256=digest(manifest), features_sha256=digest(target),
                   device=torch.cuda.get_device_name(), encoded_frames=sum(len(v) for v in features.values()))
    (args.data / 'encoding.json').write_text(json.dumps(receipt, indent=2)+'\n')
    print(json.dumps(receipt))


if __name__ == '__main__':
    main()
