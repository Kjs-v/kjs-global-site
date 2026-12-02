// Company facts, taken from kjsindia.com (exported 23 Oct 2026).
// Source text: docs/research/source/kjsindia-site-text.md

import { asset } from './assets';

export const SITE = {
  name: 'KJS India',
  tagline: 'Trusted Co-Manufacturing Partner',
  since: 2020,
  phone: '+91 97037 35666',
  whatsapp: 'https://wa.me/919703735666',
  email: 'contact@kjsindia.com',
  careers: 'hr@kjsindia.com',
  linkedin: '', // the company LinkedIn page's address; empty = the new footer shows no LinkedIn link (not known yet)
  address: 'Plot No. 1 & 2, Phase-III, IDA Pashamylaram, Patancheru, Sangareddy, Hyderabad, Telangana 502307',
  trustedBy: ['Nestlé', 'Unilever', 'Mayora', "Dr. Reddy's"], // Dr. Reddy's confirmed by Vineet, 19 Nov 2026
  certifications: [
    { name: 'ISO 9001', img: asset('/images/kjs/brand/iso-9001.jpg') },
    { name: 'ISO 14001', img: asset('/images/kjs/brand/14001.jpg') },
    { name: 'FSSC 22000', img: asset('/images/kjs/brand/Fssc.jpg') },
    { name: 'Sodexo', img: asset('/images/kjs/brand/sudexo.jpg') },
  ],
};
