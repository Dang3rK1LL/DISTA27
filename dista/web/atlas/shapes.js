// Batch the repeating pieces of the miniature railway into a few draw calls.
import * as T from './three.js';
import {delta} from './geography.js';

const palette=new Map();
function tint(color){
  if(!palette.has(color))palette.set(color,new T.Color(color));
  return palette.get(color);
}
const temp=new T.Object3D();
const up=new T.Vector3(0,1,0);

export class Parts {
  constructor(){
    this.items={cube:[],pole:[],tree:[],cone:[]};
    this.vertices=[];
    this.colors=[];
  }
  block(x,y,z,w,h,d,color,angle=0,pitch=0){
    temp.position.set(x,y,z);
    temp.rotation.set(0,-angle,pitch,'YXZ');
    temp.scale.set(w,h,d);
    temp.updateMatrix();
    this.items.cube.push([temp.matrix.clone(),tint(color)]);
  }
  rod(x,y,z,u,v,w,r,color){
    const vector=new T.Vector3(u-x,v-y,w-z),length=vector.length();
    if(length<.001)return;
    temp.position.set((x+u)*.5,(y+v)*.5,(z+w)*.5);
    temp.quaternion.setFromUnitVectors(up,vector.normalize());
    temp.scale.set(r,length,r);
    temp.updateMatrix();
    this.items.pole.push([temp.matrix.clone(),tint(color)]);
  }
  crown(x,y,z,r,h,color,conifer=false){
    temp.position.set(x,y,z);
    temp.rotation.set(0,Math.sin(x+z),0);
    temp.scale.set(r,h,r*.95);
    temp.updateMatrix();
    this.items[conifer?'cone':'tree'].push([temp.matrix.clone(),tint(color)]);
  }
  triangle(a,b,c,shade){
    this.vertices.push(...a,...b,...c);
    const {r,g,b:blue}=tint(shade);
    this.colors.push(r,g,blue,r,g,blue,r,g,blue);
  }
  ribbon(pts,width,alt,color,offset=0){
    // Offset from the polyline along its local normal, including curves.
    let a,b;
    for(let i=0;i<pts.length;i++){
      const [x,z]=pts[i],u=pts[Math.max(0,i-1)],v=pts[Math.min(pts.length-1,i+1)];
      const l=delta(u,v)||1,nx=(u[1]-v[1])/l,nz=(v[0]-u[0])/l;
      const left=offset-width/2,right=offset+width/2;
      const y=alt(x,z,i);
      const c=[x+nx*left,y,z+nz*left],d=[x+nx*right,y,z+nz*right];
      if(i){
        this.triangle(a,b,c,color);this.triangle(c,b,d,color);
      }
      a=c;b=d;
    }
  }
  solid(pts,bottom,top,wall,roof){
    const outline=delta(pts[0],pts.at(-1))<.1?pts.slice(0,-1):pts;
    if(outline.length<3)return;
    const ring=outline.map(([x,z])=>new T.Vector2(x,z));
    const triangles=T.ShapeUtils.triangulateShape(ring,[]);
    const point=(p,y)=>[p[0],typeof y==='function'?y(...p):y,p[1]];
    const upper=outline.map(p=>point(p,top));
    const lower=outline.map(p=>point(p,bottom));
    for(let i=0;i<outline.length;i++){
      const j=(i+1)%outline.length;
      this.triangle(lower[i],upper[i],upper[j],wall);
      this.triangle(lower[i],upper[j],lower[j],wall);
    }
    for(const [a,b,c] of triangles)this.triangle(upper[c],upper[b],upper[a],roof);
  }
  finish(shadow=true){
    const group=new T.Group();
    const create={
      cube:()=>new T.BoxGeometry(1,1,1),
      pole:()=>new T.CylinderGeometry(1,1,1,7),
      tree:()=>new T.IcosahedronGeometry(1,0),
      cone:()=>new T.ConeGeometry(1,2,7)
    };
    for(const [kind,instances] of Object.entries(this.items)){
      if(!instances.length)continue;
      const mat=new T.MeshLambertMaterial({flatShading:kind==='tree'||kind==='cone'});
      const batch=new T.InstancedMesh(create[kind](),mat,instances.length);
      for(let i=0;i<instances.length;i++){
        batch.setMatrixAt(i,instances[i][0]);
        batch.setColorAt(i,instances[i][1]);
      }
      batch.castShadow=shadow;
      batch.receiveShadow=true;
      batch.frustumCulled=false;
      group.add(batch);
    }
    if(this.vertices.length){
      const shape=new T.BufferGeometry();
      shape.setAttribute('position',new T.Float32BufferAttribute(this.vertices,3));
      shape.setAttribute('color',new T.Float32BufferAttribute(this.colors,3));
      shape.computeVertexNormals();
      const mesh=new T.Mesh(shape,new T.MeshLambertMaterial({side:T.DoubleSide,vertexColors:true}));
      mesh.castShadow=shadow;mesh.receiveShadow=true;
      group.add(mesh);
    }
    return group;
  }
}

// A fixed seed prevents trees and roof colours changing after a pan.
export const noise=(x,z)=>{
  const v=Math.sin(x*12.9898+z*78.233)*43758.5453;
  return v-Math.floor(v);
};
export const choose=(values,n)=>values[Math.floor(n*values.length)%values.length];

export function dispose(group){
  group.removeFromParent();
  group.traverse(mesh=>{
    if(mesh.isInstancedMesh)mesh.dispose();
    mesh.geometry?.dispose();
    if(mesh.material){
      mesh.material.map?.dispose();
      mesh.material.dispose();
    }
  });
}
